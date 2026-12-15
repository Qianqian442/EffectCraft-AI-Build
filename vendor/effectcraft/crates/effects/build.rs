use std::env;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

fn run_python(
    program: &str,
    script: &Path,
    archive: &Path,
    out: &Path,
) -> std::io::Result<Output> {
    Command::new(program)
        .arg(script)
        .arg(archive)
        .arg(out)
        .output()
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("cargo:rerun-if-env-changed=CARGO_CFG_TARGET_OS");
    let target = env::var("CARGO_CFG_TARGET_OS")?;
    if target != "android" {
        return Ok(());
    }

    let manifest = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").ok_or("missing CARGO_MANIFEST_DIR")?);
    let root = manifest.join("../../../../").canonicalize()?;
    let archive = root.join("vendor/nova-effects-source/Nova效果库-完整提取.zip");
    let script = root.join(".github/scripts/build_nova_effect_runtime.py");
    let out = PathBuf::from(env::var_os("OUT_DIR").ok_or("missing OUT_DIR")?);

    println!("cargo:rerun-if-changed={}", archive.display());
    println!("cargo:rerun-if-changed={}", script.display());

    if !archive.is_file() {
        return Err(format!("Nova effect archive is missing: {}", archive.display()).into());
    }
    if !script.is_file() {
        return Err(format!("Nova effect importer is missing: {}", script.display()).into());
    }

    let output = match run_python("python3", &script, &archive, &out) {
        Ok(result) => result,
        Err(_) => run_python("python", &script, &archive, &out)?,
    };

    if !output.status.success() {
        return Err(format!(
            "Nova effect import failed.\nstdout:\n{}\nstderr:\n{}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        )
        .into());
    }

    for line in String::from_utf8_lossy(&output.stdout).lines() {
        println!("cargo:warning={line}");
    }
    Ok(())
}