use std::{env, fs, path::PathBuf};

use naga::{
    back::wgsl::{self, WriterFlags},
    front::glsl,
    valid::{Capabilities, ValidationFlags, Validator},
    ShaderStage,
};

fn main() {
    if let Err(error) = run() {
        eprintln!("nova_glsl_to_wgsl: {error}");
        std::process::exit(2);
    }
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = env::args().skip(1);
    let input = PathBuf::from(args.next().ok_or("usage: nova_glsl_to_wgsl <input-dir> <output-dir>")?);
    let output = PathBuf::from(args.next().ok_or("usage: nova_glsl_to_wgsl <input-dir> <output-dir>")?);
    if args.next().is_some() {
        return Err("too many arguments".into());
    }
    fs::create_dir_all(&output)?;

    let mut files = fs::read_dir(&input)?
        .filter_map(Result::ok)
        .map(|entry| entry.path())
        .filter(|path| path.extension().and_then(|value| value.to_str()) == Some("glsl"))
        .collect::<Vec<_>>();
    files.sort();

    let mut frontend = glsl::Frontend::default();
    let mut rows = Vec::new();
    let mut converted = 0usize;
    let mut rejected = 0usize;

    for path in files {
        let id = path.file_stem().and_then(|value| value.to_str()).unwrap_or("unknown").to_owned();
        let source = match fs::read_to_string(&path) {
            Ok(source) => source,
            Err(error) => {
                rejected += 1;
                rows.push(serde_json::json!({"id": id, "status": "rejected", "reason": format!("read: {error}")}));
                continue;
            }
        };

        let options = glsl::Options::from(ShaderStage::Fragment);
        let module = match frontend.parse(&options, &source) {
            Ok(module) => module,
            Err(errors) => {
                rejected += 1;
                rows.push(serde_json::json!({
                    "id": id,
                    "status": "rejected",
                    "reason": format!("GLSL parse: {errors:?}")
                }));
                continue;
            }
        };

        let info = match Validator::new(ValidationFlags::all(), Capabilities::all()).validate(&module) {
            Ok(info) => info,
            Err(error) => {
                rejected += 1;
                rows.push(serde_json::json!({
                    "id": id,
                    "status": "rejected",
                    "reason": format!("Naga validation: {error}")
                }));
                continue;
            }
        };

        match wgsl::write_string(&module, &info, WriterFlags::empty()) {
            Ok(wgsl_source) => {
                fs::write(output.join(format!("{id}.wgsl")), wgsl_source)?;
                converted += 1;
                rows.push(serde_json::json!({"id": id, "status": "translated"}));
            }
            Err(error) => {
                rejected += 1;
                rows.push(serde_json::json!({
                    "id": id,
                    "status": "rejected",
                    "reason": format!("WGSL write: {error}")
                }));
            }
        }
    }

    fs::write(
        output.join("naga-report.json"),
        serde_json::to_vec_pretty(&rows)?,
    )?;
    println!(
        "Nova Naga GLSL translation: {} source files, {} translated, {} rejected",
        rows.len(),
        converted,
        rejected
    );
    if rows.is_empty() {
        return Err("no normalized GLSL input files were supplied".into());
    }
    Ok(())
}
