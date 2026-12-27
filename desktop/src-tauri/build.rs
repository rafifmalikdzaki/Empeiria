use std::process::Command;

fn main() {
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    for path in [
        "../scripts/pack.py",
        "../../empeiria.py",
        "../../faultbook",
        "../../detect",
        "../../adapters",
        "../../teach",
        "../../improve",
        "../../sandbox",
        "../../ledger",
        "../../diagnose",
    ] {
        println!("cargo:rerun-if-changed={path}");
    }
    let status = Command::new("/usr/bin/python3")
        .args(["-I", "-B", "../scripts/pack.py"])
        .arg(out.join("engine.pyz"))
        .status()
        .expect("Python 3.9+ required");
    assert!(status.success(), "Failed to package analysis engine");
    tauri_build::build()
}
