# NovaEditor 0.1128.0 source archive parts

This folder preserves the eight original archive parts uploaded on branches `Qianqian442-patch-2` through `Qianqian442-patch-9`. The original upload branches remain intact, and every part is stored byte-for-byte under `archive-parts/`.

## Integrity verification

GitHub Actions run [50821768074](https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/50821768074) verified all eight part sizes and Git blob object IDs, concatenated the parts in numerical order into a temporary ZIP, and passed the ZIP CRC test.

- Total input size: 181,509,473 bytes
- Reassembled ZIP SHA-256: `6307baf7527911c23bd5182b45fee84bb213739a737df8d5d6cfd95bc14a3443`
- ZIP entries: 576
- Uncompressed size: 26,050,002 bytes
- CRC test: passed
- Recognized source/resource files: 183

The reassembled ZIP was created only in the CI temporary directory and was not committed or extracted. The eight source parts are preserved unchanged.

## Source completeness note

The archive inventory is predominantly Android resources and shader assets (including 123 XML, 46 fragment shader, 18 compute shader and 5 GLSL files). The included `app/src/main/jniLibs/README.md` says the project's own native engine source is in `app/src/main/cpp/`, but the archive audit's extension inventory did not find C/C++ source files (`.c`, `.cc`, `.cpp`, `.h`, or `.hpp`). Therefore, this archive has passed ZIP integrity validation, but it does **not yet establish that the Nova native C++ engine source is present**.

The source archive remains separate from the older `vendor/nova-effects-source/Nova效果库-完整提取.zip` effects archive. Do not overwrite or mix those two inputs.
