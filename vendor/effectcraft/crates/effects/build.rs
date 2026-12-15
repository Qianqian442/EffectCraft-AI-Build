use std::env;
use std::path::PathBuf;
use std::process::{Command, Output};

fn run_python(program: &str, script: &PathBuf, archive: &PathBuf, out: &PathBuf) -> std::io::Result<Output> {
    Command::new(program).arg(script).arg(archive).arg(out).output()
}

fn main() {
    println!("cargo:rerun-if-env-changed=CARGO_CFG_TARGET_OS");
    let target = env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    if target != "android" {
        return;
    }
    let manifest = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").unwrap_or_default());
    let root = manifest.join("../../../../");
    let root = match root.canonicalize() {
        Ok(path) => path,
        Err(error) => panic!("cannot resolve repository root for Nova effect import: {error}"),
    };
    let archive = root.join("vendor/nova-effects-source/Nova效果库-完整提取.zip");
    let script = root.join(".github/scripts/build_nova_effect_runtime.py");
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap_or_default());
    println!("cargo:rerun-if-changed={}", archive.display());
    println!("cargo:rerun-if-changed={}", script.display());
    if !archive.is_file() {
        panic!("Nova effect archive is missing: {}", archive.display());
    }
    if !script.is_file() {
        panic!("Nova effect importer is missing: {}", script.display());
    }
    let output = match run_python("python3", &script, &archive, &out) {
        Ok(result) => result,
        Err(_) => match run_python("python", &script, &archive, &out) {
            Ok(result) => result,
            Err(error) => panic!("Python 3 is required to import bundled Nova effects: {error}"),
        },
    };
    if !output.status.success() {
        panic!(
            "Nova effect import failed.\nstdout:\n{}\nstderr:\n{}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        );
    }
    for line in String::from_utf8_lossy(&output.stdout).lines() {
        println!("cargo:warning={line}");
    }
}