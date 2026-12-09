use std::env;
use std::path::PathBuf;

fn main() {
    let manifest_dir = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").expect("manifest dir"));
    let native_root = manifest_dir.parent().expect("native-cpp directory").to_path_buf();
    let include = native_root.join("include");

    let sources = [
        native_root.join("src/parameter_controller.cpp"),
        native_root.join("src/parameter_c_api.cpp"),
    ];

    let mut build = cc::Build::new();
    build.cpp(true).std("c++20").warnings(true).include(&include);
    for source in &sources {
        println!("cargo:rerun-if-changed={}", source.display());
        build.file(source);
    }
    println!("cargo:rerun-if-changed={}", include.join("ae/core/parameter_c_api.h").display());
    println!("cargo:rerun-if-changed={}", include.join("ae/core/parameter_controller.hpp").display());

    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("android") {
        build.cpp_link_stdlib("c++_shared");
    }

    build.compile("ae_parameter_core");
}
