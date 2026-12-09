use std::env;
use std::path::PathBuf;

fn main() {
    let manifest_dir = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").expect("manifest dir"));
    let native_root = manifest_dir.parent().expect("native-cpp directory").to_path_buf();
    let include = native_root.join("include");
    let absentmotion_include = native_root.join("third_party/absentmotion");

    // Compile the actual C++ core into the Android application's native library. New engine
    // modules belong here and in the matching CMake target; never leave a tested module out
    // of the APK's linked archive.
    let sources = [
        native_root.join("src/parameter_controller.cpp"),
        native_root.join("src/parameter_c_api.cpp"),
        native_root.join("src/timeline_model.cpp"),
        native_root.join("src/timeline_c_api.cpp"),
        native_root.join("src/curve_model.cpp"),
        native_root.join("src/animation_model.cpp"),
        native_root.join("third_party/absentmotion/easing.cpp"),
    ];

    let mut build = cc::Build::new();
    build.cpp(true).std("c++20").warnings(true).include(&include).include(&absentmotion_include);
    for source in &sources {
        println!("cargo:rerun-if-changed={}", source.display());
        build.file(source);
    }

    for header in [
        "ae/core/parameter_c_api.h",
        "ae/core/parameter_controller.hpp",
        "ae/core/timeline_model.hpp",
        "ae/core/timeline_c_api.h",
        "ae/core/curve_model.hpp",
        "ae/core/animation_model.hpp",
        "third_party/absentmotion/easing.h",
    ] {
        println!("cargo:rerun-if-changed={}", include.join(header).display());
    }

    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("android") {
        build.cpp_link_stdlib("c++_shared");
    }

    build.compile("ae_native_core");
}
