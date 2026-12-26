#!/usr/bin/env python3
"""Add real Wasmi load/render regression tests for bundled frei0r C-source ports."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_FREI0R_SOURCE_TESTS_V1"
TEST_MODULE = r'''

// EFFECTCRAFT_FREI0R_SOURCE_TESTS_V1
#[cfg(test)]
mod frei0r_bundle_tests {
    use super::*;

    #[test]
    fn loads_and_renders_all_bundled_frei0r_source_filters() {
        let cases: [(&[u8], &str, &[f64]); 6] = [
            (include_bytes!("../../../assets/frei0r/ec_frei0r_brightness.wasm"), "org.effectcraft.frei0r.brightness", &[0.75]),
            (include_bytes!("../../../assets/frei0r/ec_frei0r_invert0r.wasm"), "org.effectcraft.frei0r.invert0r", &[]),
            (include_bytes!("../../../assets/frei0r/ec_frei0r_posterize.wasm"), "org.effectcraft.frei0r.posterize", &[0.5]),
            (include_bytes!("../../../assets/frei0r/ec_frei0r_threshold0r.wasm"), "org.effectcraft.frei0r.threshold0r", &[0.5]),
            (include_bytes!("../../../assets/frei0r/ec_frei0r_saturat0r.wasm"), "org.effectcraft.frei0r.saturat0r", &[0.5]),
            (include_bytes!("../../../assets/frei0r/ec_frei0r_contrast0r.wasm"), "org.effectcraft.frei0r.contrast0r", &[0.8]),
        ];

        for (bytes, expected_id, values) in cases {
            let plugin = WasmPlugin::new(bytes, "builtin:frei0r").unwrap_or_else(|error| {
                panic!("could not load {expected_id}: {error}")
            });
            assert_eq!(plugin.manifest.id, expected_id);
            assert_eq!(plugin.manifest.params.iter().map(|p| p.kind.width()).sum::<usize>(), values.len());

            let manifest = plugin.manifest.clone();
            let mut pixels = [[0.2f32, 0.12f32, 0.08f32, 1.0f32]; 4];
            let before = pixels;
            let params = PluginParams { manifest: &manifest, flat: values };
            let mut frame = PluginFrame { width: 2, height: 2, pixels: &mut pixels, scale: 1.0 };
            plugin.render(&mut frame, &params, 0.25).unwrap_or_else(|error| {
                panic!("render failed for {expected_id}: {error}")
            });
            assert!(pixels.iter().flatten().all(|value| value.is_finite()),
                    "{expected_id} produced a non-finite pixel");
            assert!(pixels.iter().flatten().all(|value| (0.0..=1.0).contains(value)),
                    "{expected_id} produced a value outside SDR range");
            assert!(before.iter().zip(pixels.iter()).any(|(old, new)| {
                old.iter().zip(new.iter()).any(|(a, b)| (a - b).abs() > 0.0001)
            }), "{expected_id} did not change the test frame");
        }
    }
}
'''


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/plugin/src/wasm.rs"
    if not path.is_file():
        raise SystemExit(f"Missing Wasmi runtime source: {path}")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("Frei0r Wasmi regression tests are already installed.")
        return
    path.write_text(source.rstrip() + "\n\n" + TEST_MODULE + "\n", encoding="utf-8")
    print("Added Wasmi tests that load and render all six pinned frei0r C-source modules.")


if __name__ == "__main__":
    main()
