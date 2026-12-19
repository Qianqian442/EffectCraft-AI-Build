# NovaEditor 0.1128.0 source audit and Ae port plan

## Source identity

- Supplied archive: `NovaEditor-0.1128.0-source.zip`
- SHA-256: `310b9fc51faa60d1b32c1111094e1afba9bfc3db9d2e3a7114173941aafe204c`
- Archive size: 213,945,928 bytes
- Review scope: supplied source tree, build files, project documentation, license notices, native source and effect XML.
- No reverse engineering or decompilation was performed.

The archive is currently a conversation attachment. It has **not** been committed to this repository, and GitHub Actions cannot read the attachment path directly.

## Measured source contents

The project is a complete Android application source tree, not only an effect archive.

- Android application module: `app`
- Android Gradle plugin: 9.1.1
- Java toolchain: 21
- NDK: 27.2.12479018
- CMake: 3.22.1
- Compile/target SDK: 37
- Minimum SDK: 26
- Declared native ABIs: `arm64-v8a` and `armeabi-v7a`
- Native code: C++ engine, JNI bridge and CMake project under `app/src/main/cpp`
- Main Android app entry: `com.novaeditor.MainActivity`
- Application class: `NovaApp`

The archive contains 1,997 effect XML files. Host-side parsing found unique effect IDs and valid XML roots for all 1,997 files. Static inventory reported 3,333 shader sections. These counts describe the source catalogue and do not mean every entry is runnable in Ae.

### Native host validation

The C++ engine was built on the host using its supplied host-build configuration.

- Curve/timeline test executable: 13 cases passed.
- Effect XML catalogue inspection: 1,997 effects, 370 multi-pass effects, 3,333 shader sections, 0 parse failures.
- CTest: 1/1 test passed.

These are host-side CPU/static checks only. They are not an Android NDK build, GLES driver compile, GPU render test, or validation on an Android phone.

### Renderer split

The C++ layer contains the XML parser and curve/timeline/effect/shader helper code plus a JNI bridge. The Android Java tree also contains the actual effect/runtime and GLES-facing rendering path. Therefore, copying only the C++ folder would not bring the full Nova effect renderer into Ae.

The source documentation describes GLES 3.00 shader execution and chained passes. The measured multi-pass count above differs from the count stated in one documentation page; use the executable's measured output for the current audit.

## License and packaging notes

The top-level project includes `LICENSE`, `NOTICE`, and `THIRD_PARTY_NOTICES.md`. The top-level license declares MIT. Bundled third-party components have their own notices and terms; those notices must travel with any redistributed binaries or source. The Discord SDK notice, in particular, restricts standalone redistribution.

The app module currently uses the Android application plugin and has its own application ID, launcher activity and custom Application class. It is not already an Android Library/AAR.

A direct app-to-AAR conversion would need more than changing the Gradle plugin:
- remove the NE launcher intent filters from the merged manifest while retaining an internal Activity entry;
- resolve `NovaApp` initialization so Ae retains a single host Application class;
- filter permissions and components that Ae must not inherit, including microphone access;
- preserve the module namespace, resource references, JNI libraries, native ABI filters and no-compress asset extensions;
- isolate app-specific billing, Discord, notification, update and network integrations where they are not required by the embedded renderer;
- verify source and third-party notices in the final APK.

The archive contains a Gradle wrapper properties file but no executable wrapper script/jar. The supplied build notes ask the builder to generate the wrapper. The host environment used for this audit did not have an Android SDK/NDK installation or a configured Gradle wrapper, so no Android APK/AAR build is claimed here.

## Recommended Ae integration boundary

Preserve the current four editing layouts: Ae, am布局, CapCraft and NV. Do not mix the NovaEditor UI into their pages and do not replace their native parameter panels.

Treat the NovaEditor source as a shared effect-runtime candidate:

1. Extract the smallest self-contained runtime module needed to parse its effect descriptions, compile/bind GLES shaders, allocate multi-pass targets and resolve effect resources.
2. Keep the existing per-layout parameter UI. Map each layout's native control values into a stable internal effect invocation contract at render time; do not make all layouts adopt one parameter editor.
3. Reconcile effect IDs against the already-imported shared catalogue before adding entries, preventing duplicate IDs or duplicate categories.
4. Add adapters by renderer capability: simple one-pass image shader, multi-pass image shader, external texture/resource input, script/controller-driven effect, and specialized 3D/element stage. Do not mark catalogue-only entries as runnable.
5. Apply the Android GLES memory guard before multi-pass allocation, with a controlled fallback to the original frame on failure.
6. Build and validate the Android-native runtime on ARM64 first. Keep 32-bit ABI support optional and separate from the primary 64-bit target.

## Acceptance gates before enabling any new Nova-backed effect

- Android ARM64 CMake/NDK build succeeds.
- Java/JNI integration compiles against the actual Ae host project.
- GLES shader compilation passes on a real Android GLES 3.0 implementation or equivalent device-capability test.
- Default/min/max parameter fixtures produce stable output for each supported layout adapter.
- Multi-pass chains respect the existing memory budget and reject unsupported pass contracts before allocation.
- External resources, scripts, and specialized stages are explicitly supported or explicitly marked pending.
- No camera/microphone permission is introduced by the merged manifest.
- Top-level and third-party notices are retained.
- Ae/AM/CapCraft/NV UI and parameter-editing behavior remain unchanged.

## Current blocker for CI integration

The archive can be inspected in this conversation but is not available to the repository's GitHub Actions runner. Before building the NE-derived Android module in CI, place this exact archive at a stable HTTPS download location accessible to the workflow (for example, an R2 object URL) and provide that URL. Do not treat the archive as committed until the repository reports the source object and its SHA-256.
