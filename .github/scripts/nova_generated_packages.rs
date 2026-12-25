use concat_effects::{Catalogue, Package};
use std::path::PathBuf;

#[test]
fn every_converted_nova_package_loads_through_capcraft_native_loader() {
    let root = PathBuf::from(
        std::env::var_os("NOVA_CONVERTED_PACKAGES")
            .expect("NOVA_CONVERTED_PACKAGES must point to the generated package directory"),
    );
    let mut folders = std::fs::read_dir(&root)
        .expect("generated Nova package directory")
        .map(|entry| entry.expect("directory entry").path())
        .filter(|path| path.is_dir() && path.join("effect.toml").is_file())
        .collect::<Vec<_>>();
    folders.sort();
    assert!(!folders.is_empty(), "the conservative GLSL/Naga gate produced no packages");

    let mut catalogue = Catalogue::new();
    for folder in &folders {
        let folder_id = folder.file_name().and_then(|value| value.to_str()).expect("UTF-8 folder name");
        let package = Package::from_folder(folder)
            .unwrap_or_else(|error| panic!("{}: {error}", folder.display()));
        assert_eq!(package.id(), folder_id, "folder name must equal manifest ID");
        assert!(package.shader().is_some(), "{} has no compiled native WGSL shader", package.id());
        assert!(
            package.id().starts_with("capcraft.nova-"),
            "{} does not use a permitted built-in namespace",
            package.id()
        );
        catalogue.add(package).unwrap_or_else(|error| panic!("{}: {error}", folder.display()));
    }
    assert_eq!(catalogue.packages().count(), folders.len());
    println!(
        "Native CapCraft package loader accepted {} conservative Nova WGSL packages.",
        folders.len()
    );
}
