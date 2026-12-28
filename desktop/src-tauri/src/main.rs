use serde_json::Value;
use std::{
    io::Write,
    process::{Command, Stdio},
};
use tempfile::NamedTempFile;

const ENGINE: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/engine.pyz"));
const UNAVAILABLE: &str = "The local analysis engine could not start. Check Python 3.9 or later.";
const INVALID: &str = "Request rejected. Check your input and the private recording folder.";

fn engine(payload: Value) -> Result<Value, String> {
    let op = payload.get("op").and_then(Value::as_str).ok_or(INVALID)?;
    let input = serde_json::to_vec(&payload).map_err(|_| INVALID)?;
    if input.len() > 16 * 1024 * 1024 || op.is_empty() {
        return Err(INVALID.to_string());
    }
    let mut file = NamedTempFile::new().map_err(|_| UNAVAILABLE)?;
    file.write_all(ENGINE).map_err(|_| UNAVAILABLE)?;
    let mut app = Command::new("/usr/bin/python3");
    app.env_clear()
        .env("PATH", "/usr/bin:/bin")
        .env("LANG", "C.UTF-8");
    for k in ["HOME", "FAULT_LEDGER_HOME", "XDG_RUNTIME_DIR"] {
        if let Some(val) = std::env::var_os(k) {
            app.env(k, val);
        }
    }
    if matches!(op, "list" | "ask") && payload["scope"] == "example" {
        for (k, v) in
            std::env::vars_os().filter(|(k, _)| k.to_str() == Some("EMPEIRIA_EXAMPLE_KEY"))
        {
            app.env(k, v);
        }
    }
    let mut child = app
        .args(["-I", "-B"])
        .arg(file.path())
        .arg("request")
        .current_dir("/")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| UNAVAILABLE)?;
    let written = child.stdin.take().ok_or(UNAVAILABLE)?.write_all(&input);
    let output = child.wait_with_output().map_err(|_| UNAVAILABLE)?;
    if !output.status.success() || written.is_err() {
        return Err(match op {
            "import" => {
                "Could not read an ATIF session. Use uncompressed JSON or JSONL up to 8 MiB."
            }
            "trial_start" => "Review the current group again and check that Git is available.",
            "check_report" => "No eligible fault. Only a complete, linked report with a zero exit and failed validation qualifies.",
            "probe" => "Could not run this test. Check Docker and the local lab image.",
            "sandbox_report" | "sandbox_python" => "Check the draft size, then retry once any current sandbox run finishes.",
            "project_ask" | "ask" => "Could not answer this question. Check the selected mode and try again.",
            "project_search" => "Search for up to 32 words in the selected project.",
            "project" | "projects" | "project_trajectory" | "project_sources" => "Could not read this project. Refresh to check for new evidence.",
            _ => INVALID,
        }
        .into());
    }
    serde_json::from_slice(&output.stdout).map_err(|_| INVALID.to_string())
}

#[tauri::command]
async fn request(payload: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || engine(payload))
        .await
        .map_err(|_| UNAVAILABLE.to_string())?
}

fn main() {
    let mut app = tauri::Builder::default();
    if std::env::args_os().skip(1).any(|arg| arg == "--sandbox") {
        app = app.append_invoke_initialization_script(";window.__EMPEIRIA_SANDBOX__ = true;");
    } else if std::env::args_os().skip(1).any(|arg| arg == "--studies") {
        app = app.append_invoke_initialization_script(";window.__EMPEIRIA_STUDIES__ = true;");
    } else if std::env::args_os().skip(1).any(|arg| arg == "--projects") {
        app = app.append_invoke_initialization_script(";window.__EMPEIRIA_PROJECTS__ = true;");
    }
    app.invoke_handler(tauri::generate_handler![request])
        .run(tauri::generate_context!())
        .expect("Could not run Empeiria");
}

#[cfg(test)]
mod tests {
    use super::engine;
    use serde_json::json;

    #[test]
    fn bundled_engine_has_no_shell_operation() {
        assert!(engine(json!({"op":"execute","command":"exit"})).is_err());
        assert!(engine(json!({"op":"list","scope":"../x"})).is_err());
    }

    #[test]
    fn example_is_available_without_reading_local_sessions() {
        let result = engine(json!({"op":"inspect","scope":"example","run_id":"example"})).unwrap();
        assert_eq!(result["events"].as_array().unwrap().len(), 8);
        assert_eq!(result["example"], true);
    }
}
