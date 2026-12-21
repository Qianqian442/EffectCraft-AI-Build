use concat_effects::Package;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let packages = manifest.join("packages");
    let input = PathBuf::from(std::env::var("NOVA_BATCH_PACKAGE_LIST")?);
    let output = PathBuf::from(std::env::var("NOVA_BATCH_ACCEPTED_LIST")?);
    let rows = fs::read_to_string(&input)?;
    let mut accepted = Vec::new();
    let mut rejected = Vec::new();

    for line in rows.lines().filter(|line| !line.trim().is_empty()) {
        let (source_id, package_id) = line
            .split_once('\t')
            .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidData, "invalid package list row"))?;
        let folder = packages.join(package_id);
        match Package::from_folder(&folder) {
            Ok(package) if package.id() == package_id => {
                accepted.push(format!("{source_id}\t{package_id}"));
            }
            Ok(package) => {
                rejected.push(format!("{source_id}: package ID mismatch {} != {package_id}", package.id()));
                let _ = fs::remove_dir_all(&folder);
            }
            Err(error) => {
                rejected.push(format!("{source_id}: {error}"));
                let _ = fs::remove_dir_all(&folder);
            }
        }
    }

    fs::write(&output, if accepted.is_empty() { String::new() } else { accepted.join("\n") + "\n" })?;
    println!("Nova native WGSL packages accepted by CapCraft/Naga: {}", accepted.len());
    println!("Nova native WGSL packages rejected by CapCraft/Naga: {}", rejected.len());
    for error in rejected.iter().take(40) {
        eprintln!("REJECTED {error}");
    }

    let minimum = std::env::var("NOVA_CAPCRAFT_MIN_WGSL_EFFECTS")
        .ok()
        .and_then(|value| value.parse::<usize>().ok())
        .unwrap_or(20);
    if accepted.len() < minimum {
        return Err(format!("Naga-accepted Nova WGSL batch too small: {} < {minimum}", accepted.len()).into());
    }
    Ok(())
}
