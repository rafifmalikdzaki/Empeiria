"""Build and verify a Linux release from the current checkout and cached dependencies."""

import configparser
import gzip
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path


def environment(repo, env):
    """Use Cargo's argument separator so a space in a path stays inside a flag."""
    result = env.copy()
    encoded = result.pop("CARGO_ENCODED_RUSTFLAGS", None)
    flags = result.pop("RUSTFLAGS", "").split() if encoded is None else []
    if encoded:
        flags = encoded.split("\x1f")
    roots = [(env["HOME"], "/builder")]
    for variable, alias in (
        ("CARGO_HOME", "/rust/cargo"),
        ("RUSTUP_HOME", "/rust/rustup"),
    ):
        if env.get(variable):
            roots.append((env[variable], alias))
    roots.append((str(repo), "/empeiria"))
    for source, replacement in roots:
        if not Path(source).is_absolute() or source == "/" or "\x1f" in source:
            raise ValueError("expected absolute build roots")
        flags.append(f"--remap-path-prefix={source}={replacement}")
    result.update(
        CARGO_ENCODED_RUSTFLAGS="\x1f".join(flags),
        CARGO_NET_OFFLINE="true",
        npm_config_offline="true",
    )
    return result, [os.fsencode(key) for key, _ in roots]


def verify_desktop(archive, notices):
    """Verify each installed launcher action and the dependency notices."""

    def read(name):
        matches = [m for m in archive if m.name.removeprefix("./") == name]
        if len(matches) != 1 or not matches[0].isfile() or not matches[0].mode & 4:
            raise ValueError("missing, duplicate or unreadable desktop file")
        return archive.extractfile(matches[0]).read()

    launcher = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    launcher.optionxform = str
    try:
        launcher.read_string(read("usr/share/applications/Empeiria.desktop").decode())
    except configparser.Error:
        raise ValueError("invalid desktop entry") from None
    if (
        launcher.get("Desktop Entry", "Actions", fallback=None)
        != "Projects;Sandbox;Studies;"
    ):
        raise ValueError("missing desktop actions")
    for action in ("Projects", "Sandbox", "Studies"):
        command = launcher.get(f"Desktop Action {action}", "Exec", fallback=None)
        if command != f"empeiria --{action.lower()}":
            raise ValueError(f"incorrect {action} desktop action")
    if len(notices) == 0 or any(
        not data or read(path) != data for path, data in notices.items()
    ):
        raise ValueError("missing or incorrect dependency notices")


def verify(binary, package, paths, *, notices=None):
    """Inspect our build output in memory. Never extract an archive into the checkout."""

    def check(data):
        if any(prefix in data for prefix in paths):
            raise ValueError("local build path found in release")

    check(binary)
    for name in ("control", "data"):
        compressed = subprocess.check_output(
            ["ar", "p", str(package), name + ".tar.gz"]
        )
        raw = gzip.decompress(compressed)
        check(raw)
        try:
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
                target = "control" if name == "control" else "usr/bin/empeiria"
                matches = [m for m in archive if m.name.removeprefix("./") == target]
                if len(matches) != 1 or not matches[0].isfile():
                    raise ValueError("missing or duplicate package member")
                if name == "data":
                    if notices is not None:
                        verify_desktop(archive, notices)
                    # The bundler stamps the distribution type into its executable.
                    expected = binary.replace(
                        b"BUNDLE_TYPE_VAR_UNK", b"BUNDLE_TYPE_VAR_DEB"
                    )
                    if archive.extractfile(matches[0]).read() != expected:
                        raise ValueError(
                            "packaged executable differs from the checked build"
                        )
        except tarfile.TarError as exc:
            raise ValueError("malformed Debian member") from exc


def main():
    desktop = Path(__file__).resolve().parents[1]
    env, paths = environment(desktop.parent, os.environ)
    native = desktop / "src-tauri"
    meta = subprocess.check_output(
        [
            "cargo",
            "metadata",
            "--format-version",
            "1",
            "--locked",
            "--offline",
            "--no-deps",
        ],
        cwd=native,
        env=env,
    )
    target = Path(json.loads(meta)["target_directory"]) / "release"
    config = json.loads((native / "tauri.conf.json").read_bytes())
    subprocess.run(
        ["npm", "run", "tauri", "--", "build", "--bundles", "deb"],
        check=True,
        cwd=desktop,
        env=env,
    )
    bundles = list(
        (target / "bundle" / "deb").glob(f"Empeiria_{config['version']}_*.deb")
    )
    if len(bundles) != 1:
        raise ValueError("expected one Debian bundle for this version")
    notices = {
        "usr/share/doc/empeiria/THIRD_PARTY_LICENSES.md": (
            desktop / "dist/THIRD_PARTY_LICENSES.md"
        ).read_bytes(),
        "usr/share/doc/empeiria/Prompt-Kit-LICENSE.txt": (
            desktop / "src/components/prompt-kit/LICENSE"
        ).read_bytes(),
        "usr/share/doc/empeiria/Public-Sans-OFL.txt": (
            desktop / "src/fonts/OFL.txt"
        ).read_bytes(),
    }
    verify((target / "empeiria").read_bytes(), bundles[0], paths, notices=notices)
    print("Verified standalone executable and", bundles[0].name)


if __name__ == "__main__":
    main()
