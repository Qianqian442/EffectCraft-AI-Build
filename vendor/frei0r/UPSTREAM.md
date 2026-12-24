# Frei0r source attribution and licensing

- Upstream project: https://github.com/dyne/frei0r
- Pinned source commit: 918cfe5e4f31fa142e3588682aa9b52857a1fcb1
- Upstream repository license metadata: GPL-2.0. Selected C source files preserve their original GPL notices, which allow GPL version 2 or any later version.
- `COPYING` is the GPL version 2 license text supplied by upstream.
- Source files below this directory are copied from that exact commit; their copyright and license headers remain intact.
- `adapter/ae_frei0r_wasm_adapter.c` and `wasm-libc/*` are Ae-written bridge/runtime support, not upstream frei0r source.
- The Android build compiles each selected filter source with the bridge into a sandboxed EffectCraft API-v1 WebAssembly module.
- The bridge accepts frei0r FILTER plugins using RGBA8888 or BGRA8888 and parameter types BOOL, DOUBLE, COLOR and POSITION. It excludes generators, mixers, PACKED32, strings and unknown ABI extensions.
- The first bundle is a selected six-module port, not the complete frei0r collection. Each WASM module imports no host functions and is loaded through Ae's existing Wasmi sandbox.
- GPL-2.0 obligations apply to the bundled upstream source and compiled derived modules. Keep this source and license in the public project and include the license in distributed source/binary notices.
