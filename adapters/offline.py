"""Single-turn worker profiles. Run exclusively in a loopback-only network namespace."""

import json
import shutil
from pathlib import Path

PROFILES = {"A": "codex", "B": "claude", "C": "opencode"}


def command(worker, question, port):
    if worker not in PROFILES or type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("unknown profile or port")
    name = PROFILES[worker]
    binary = shutil.which(name)
    if not binary:
        raise FileNotFoundError(name)
    addr = f"http://127.0.0.1:{port}"
    env = {
        "HOME": "/home/worker",
        "PATH": "/bin:/usr/bin",
        "USER": "worker",
        "LANG": "C.UTF-8",
        "TERM": "dumb",
        "NO_COLOR": "1",
    }
    if worker == "A":
        opts = [
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--disable",
            "hooks",
            "--disable",
            "plugins",
            "--no-read-memories",
            "--no-subagents",
            "--web-search",
            "disabled",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--json",
            "-c",
            'model_provider="offline"',
            "-c",
            f'model_providers.offline={{name="Local",base_url="{addr}/v1",wire_api="responses",requires_openai_auth=false,request_max_retries=0,stream_max_retries=0}}',
            "-m",
            "local",
        ]
    elif worker == "B":
        env.update(
            ANTHROPIC_BASE_URL=addr,
            ANTHROPIC_API_KEY="offline",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            DISABLE_AUTOUPDATER="1",
        )
        opts = [
            "-p",
            "--bare",
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--tools",
            "",
            "--strict-mcp-config",
            "--model",
            "local",
            "--system-prompt",
            "You are a coding agent reviewing a local Python task. Follow the output protocol exactly.",
        ]
    else:
        config = {
            "provider": {
                "offline": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Local",
                    "options": {"baseURL": addr + "/v1", "apiKey": "offline"},
                    "models": {
                        "local": {
                            "name": "Local",
                            "limit": {"context": 10240, "output": 512},
                        }
                    },
                }
            },
            "permission": {"*": "deny"},
            "enabled_providers": ["offline"],
            "model": "offline/local",
            "small_model": "offline/local",
        }
        env.update(
            OPENCODE_CONFIG_CONTENT=json.dumps(config),
            OPENCODE_DISABLE_AUTOUPDATE="1",
            OPENCODE_DISABLE_MODELS_FETCH="1",
            OPENCODE_DISABLE_DEFAULT_PLUGINS="1",
        )
        opts = ["run", "--standalone", "--format", "json", "--model", "offline/local"]
    # Keep the only binary mount outside /usr, which is read-only.
    mount = f"/worker/{name}"
    return [
        "bwrap",
        "--die-with-parent",
        "--new-session",
        "--unshare-pid",
        "--unshare-user",
        "--uid",
        "1000",
        "--gid",
        "1000",
        "--unshare-ipc",
        "--unshare-uts",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib",
        "/lib64",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--dir",
        "/home/worker",
        "--dir",
        "/task",
        "--chdir",
        "/task",
        "--ro-bind",
        str(Path(binary).resolve()),
        mount,
        "--clearenv",
        *(v for key, val in env.items() for v in ("--setenv", key, val)),
        "--",
        mount,
        *opts,
        question,
    ]
