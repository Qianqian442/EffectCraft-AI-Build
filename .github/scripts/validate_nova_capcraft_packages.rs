use std::{env, fs, path::PathBuf};

use concat_effects::Package;

fn main() {
    if let Err(error) = run() {
        eprintln!("validate_nova_capcraft_packages: {error}");
        std::process::exit(2);
    }
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = env::args().skip(1);
    let root = PathBuf::from(args.next().ok_or("usage: validate_nova_capcraft_packages <package-dir> <report.tsv>")?);
    let report = PathBuf::from(args.next().ok_or("usage: validate_nova_capcraft_packages <package-dir> <report.tsv>")?);
    if args.next().is_some() {
        return Err("too many arguments".into());
    }
    let mut folders = fs::read_dir(&root)?
        .filter_map(Result::ok)
        .map(|entry| entry.path())
        .filter(|path| path.is_dir())
        .collect::<Vec<_>>();
    folders.sort();

    let mut rows = Vec::new();
    let mut accepted = 0usize;
    let mut rejected = 0usize;
    for folder in folders {
        let id = folder.file_name().and_then(|value| value.to_str()).unwrap_or("unknown").to_owned();
        let manifest_path = folder.join("effect.toml");
        let shader_path = folder.join("effect.wgsl");
        let result = (|| -> Result<(), String> {
            let manifest = fs::read_to_string(&manifest_path)
                .map_err(|error| format!("manifest read: {error}"))?;
            let shader = fs::read_to_string(&shader_path)
                .map_err(|error| format!("WGSL read: {error}"))?;
            let package = Package::from_sources(&manifest, None, Some(&shader))
                .map_err(|error| format!("native CapCraft package validation: {error}"))?;
            if package.shader().is_none() {
                return Err("CapCraft accepted a package without a native GPU shader".to_owned());
            }
            Ok(())
        })();

        match result {
            Ok(()) => {
                accepted += 1;
                rows.push(format!("{id}\taccepted"));
            }
            Err(reason) => {
                rejected += 1;
                rows.push(format!("{id}\trejected\t{}", reason.replace('\t', " ").replace('\n', " ").replace('\r', " ")));
            }
        }
    }
    if rows.is_empty() {
        return Err("no Nova WGSL package directories were supplied".into());
    }
    if let Some(parent) = report.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(&report, rows.join("\n") + "\n")?;
    println!(
        "Native CapCraft package validation: {} packages, {} accepted, {} rejected",
        rows.len(),
        accepted,
        rejected
    );
    if accepted == 0 {
        return Err("no generated Nova WGSL package passed the native CapCraft loader".into());
    }
    Ok(())
}
