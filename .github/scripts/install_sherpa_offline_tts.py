#!/usr/bin/env python3
"""Bundle offline Chinese Sherpa-ONNX TTS and an independent SoundTouch pitch DSP for Ae."""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

SHERPA_VERSION = "2.0.3"
AAR_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/v{SHERPA_VERSION}/sherpa-onnx-{SHERPA_VERSION}.aar"
AAR_SHA256 = "4c766e2e74c9d33d595338c21fe3b305c73ba45d47e96a235675c33142a2ec50"
JVM_JAR_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/v{SHERPA_VERSION}/sherpa-onnx-jvm-{SHERPA_VERSION}.jar"
JVM_JAR_SHA256 = "ad69b6a54462ba3671782617b11d35975c8d6b7c84ae11765e3a06dd0c56c0e5"
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-vits-zh-ll.tar.bz2"
SOUNDTOUCH_URL = "https://github.com/hipxel/soundtouch-android/archive/1e0fad0e849d24d313a3e2d891620eae582ae992.tar.gz"
PITCH_CMAKE = r"""
cmake_minimum_required(VERSION 3.18)
project(AePitchShifter LANGUAGES C CXX)
add_subdirectory(soundtouch)
add_library(AePitchShifter SHARED AePitchShifter.cpp)
target_include_directories(AePitchShifter PRIVATE soundtouch/include)
target_link_libraries(AePitchShifter PRIVATE SoundTouch log)
target_compile_options(AePitchShifter PRIVATE -fno-rtti -fvisibility=hidden -O3)
set_target_properties(AePitchShifter PROPERTIES CXX_STANDARD 11)
"""
PITCH_CPP = r"""
#include <jni.h>
#include <SoundTouch.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

using soundtouch::SoundTouch;
using soundtouch::SAMPLETYPE;

extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_artcraft_effectcraft_EffectCraftActivity_pitchShiftSamples(
        JNIEnv* env, jclass, jfloatArray input, jint sampleRate, jdouble semitones) {
    if (input == nullptr || sampleRate < 8000 || sampleRate > 96000 ||
        !std::isfinite(semitones) || semitones < -12.0 || semitones > 12.0) {
        return nullptr;
    }
    const jsize count = env->GetArrayLength(input);
    if (count <= 0 || count > 8000000) return nullptr;

    try {
    jboolean copied = JNI_FALSE;
    jfloat* source = env->GetFloatArrayElements(input, &copied);
    if (source == nullptr) return nullptr;

    std::vector<SAMPLETYPE> pcm;
    pcm.resize(static_cast<size_t>(count));
    for (jsize i = 0; i < count; ++i) {
        const float v = std::max(-1.0f, std::min(1.0f, source[i]));
        pcm[static_cast<size_t>(i)] = static_cast<SAMPLETYPE>(v * 32767.0f);
    }
    env->ReleaseFloatArrayElements(input, source, JNI_ABORT);

    SoundTouch processor;
    processor.setSampleRate(static_cast<unsigned int>(sampleRate));
    processor.setChannels(1);
    processor.setPitchSemiTones(static_cast<double>(semitones));
    processor.putSamples(pcm.data(), static_cast<unsigned int>(pcm.size()));
    processor.flush();

    const unsigned int available = processor.numSamples();
    if (available == 0 || available > 12000000U) return nullptr;
    std::vector<SAMPLETYPE> shifted(available);
    const unsigned int received = processor.receiveSamples(shifted.data(), available);
    if (received == 0) return nullptr;

    jfloatArray output = env->NewFloatArray(static_cast<jsize>(received));
    if (output == nullptr) return nullptr;
    std::vector<jfloat> values(received);
    for (unsigned int i = 0; i < received; ++i) {
        values[i] = static_cast<float>(shifted[i]) / 32768.0f;
    }
    env->SetFloatArrayRegion(output, 0, static_cast<jsize>(received), values.data());
    return output;
    } catch (...) {
        // An oversized pitch-shift allocation must fail the current voice render,
        // never unwind through JNI and terminate the Android process.
        return nullptr;
    }
}
"""

def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > 1024:
        return
    temporary = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "Ae-Android-Builder"})
    with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    if temporary.stat().st_size < 1024:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Download is unexpectedly small: {url}")
    temporary.replace(target)

def make_native_only_aar(source: Path, destination: Path) -> None:
    """Keep Android JNI payloads but use the matching Java API from the release JVM JAR."""
    with zipfile.ZipFile(source, "r") as bundle:
        names = set(bundle.namelist())
        if "classes.jar" not in names:
            raise RuntimeError("Sherpa Android AAR is missing classes.jar; cannot separate its Java API.")
        if not any(name.startswith("jni/arm64-v8a/") and name.endswith(".so") for name in names):
            raise RuntimeError("Sherpa Android AAR has no ARM64 native libraries.")

        empty_jar_buffer = io.BytesIO()
        with zipfile.ZipFile(empty_jar_buffer, "w", zipfile.ZIP_DEFLATED) as empty_jar:
            empty_jar.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n\n")

        destination.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as native_bundle:
            for entry in bundle.infolist():
                if entry.filename == "classes.jar":
                    continue
                native_bundle.writestr(entry, bundle.read(entry.filename))
            # AAR tooling expects this entry; all Java classes come from the verified JVM JAR.
            native_bundle.writestr("classes.jar", empty_jar_buffer.getvalue(), zipfile.ZIP_DEFLATED)


def verify_jvm_api(jar_path: Path) -> None:
    required = (
        "com/k2fsa/sherpa/onnx/OfflineTts.class",
        "com/k2fsa/sherpa/onnx/GeneratedAudio.class",
        "com/k2fsa/sherpa/onnx/LibraryUtils.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsVitsModelConfig.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsVitsModelConfig$Builder.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsModelConfig.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsModelConfig$Builder.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsConfig.class",
        "com/k2fsa/sherpa/onnx/OfflineTtsConfig$Builder.class",
    )
    with zipfile.ZipFile(jar_path, "r") as api:
        names = set(api.namelist())
        missing = [name for name in required if name not in names]
        if missing:
            raise RuntimeError("Sherpa JVM API JAR is missing required classes: " + ", ".join(missing))
        for name in (
            "com/k2fsa/sherpa/onnx/OfflineTtsVitsModelConfig.class",
            "com/k2fsa/sherpa/onnx/OfflineTtsModelConfig.class",
            "com/k2fsa/sherpa/onnx/OfflineTtsConfig.class",
        ):
            if b"builder" not in api.read(name):
                raise RuntimeError(f"Sherpa JVM API does not expose the expected builder(): {name}")


def extract_safe(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with tarfile.open(archive, "r:*") as tar:
        for member in tar.getmembers():
            target = (destination / member.name).resolve()
            if target != root and root not in target.parents:
                raise RuntimeError(f"Unsafe archive path: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:
                    raise RuntimeError(f"Cannot extract: {member.name}")
                with source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, length=1024 * 1024)
            else:
                raise RuntimeError(f"Unsupported archive entry: {member.name}")

def find_ndk() -> Path:
    candidates = [
        os.environ.get("ANDROID_NDK_HOME"),
        os.environ.get("ANDROID_NDK_ROOT"),
        os.environ.get("NDK_HOME"),
    ]
    sdk = Path(os.environ.get("ANDROID_SDK_ROOT", os.environ.get("ANDROID_HOME", "/usr/local/lib/android/sdk")))
    if sdk.is_dir():
        candidates.extend(str(p) for p in sorted((sdk / "ndk").glob("*"), reverse=True))
    for value in candidates:
        if value:
            path = Path(value)
            if (path / "build" / "cmake" / "android.toolchain.cmake").is_file():
                return path
    raise RuntimeError("Android NDK not found; cannot compile local pitch processor.")

def install_gradle_dependency(builder: Path) -> None:
    source = builder / "lib" / "android_project.py"
    text = source.read_text(encoding="utf-8")
    marker = "AE_SHERPA_OFFLINE_TTS_JVM_API_V2"
    dependency_block = (
        "    // " + marker + "\n"
        "    implementation files('libs/sherpa-onnx-2.0.3-native.aar')\n"
        "    implementation files('libs/sherpa-onnx-jvm-2.0.3.jar')"
    )
    if marker in text:
        if "sherpa-onnx-2.0.3-native.aar" not in text or "sherpa-onnx-jvm-2.0.3.jar" not in text:
            raise RuntimeError("Sherpa JVM API dependency marker exists but its dependencies are incomplete.")
        return

    legacy_block = (
        "    // AE_SHERPA_OFFLINE_TTS_AAR_V1\n"
        "    implementation files('libs/sherpa-onnx-2.0.3.aar')"
    )
    if legacy_block in text:
        text = text.replace(legacy_block, dependency_block, 1)
    else:
        anchor = "implementation 'androidx.games:games-activity:4.4.0'"
        if text.count(anchor) != 1:
            raise RuntimeError("Cannot locate Android Gradle dependency anchor in android_project.py")
        text = text.replace(anchor, anchor + "\n" + dependency_block, 1)
    source.write_text(text, encoding="utf-8")

def install_extra_jni(builder: Path, library: Path) -> None:
    target = builder / "templates" / "android-extra-jniLibs" / "arm64-v8a" / "libAePitchShifter.so"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(library, target)

    common = builder / "lib" / "build-common.sh"
    text = common.read_text(encoding="utf-8")
    marker = "AE_SOUNDTOUCH_PITCH_DSP_V1"
    if marker not in text:
        anchor = 'GRADLE_JDK="$(find_gradle_jdk || true)"'
        block = (
            '# ' + marker + '\n'
            'EXTRA_JNILIBS="$ROOT/templates/android-extra-jniLibs"\n'
            'if [[ -d "$EXTRA_JNILIBS" ]]; then\n'
            '    mkdir -p "$ANDROID_DIR/jniLibs"\n'
            '    cp -a "$EXTRA_JNILIBS/." "$ANDROID_DIR/jniLibs/"\n'
            'fi\n\n'
        )
        if text.count(anchor) != 1:
            raise RuntimeError("Cannot locate Gradle boundary in build-common.sh")
        text = text.replace(anchor, block + anchor, 1)
        common.write_text(text, encoding="utf-8")

def main() -> None:
    builder = Path(os.environ.get("ARTCRAFT_DIR", "")).resolve()
    if not builder.is_dir():
        raise SystemExit("ARTCRAFT_DIR is required.")
    workspace = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir()))
    cache = workspace / "ae-offline-tts-cache"
    cache.mkdir(parents=True, exist_ok=True)

    aar = cache / f"sherpa-onnx-{SHERPA_VERSION}.aar"
    download(AAR_URL, aar)
    digest = hashlib.sha256(aar.read_bytes()).hexdigest()
    if digest != AAR_SHA256:
        raise RuntimeError(f"Sherpa AAR SHA-256 mismatch: {digest}")

    jvm_jar = cache / f"sherpa-onnx-jvm-{SHERPA_VERSION}.jar"
    download(JVM_JAR_URL, jvm_jar)
    jar_digest = hashlib.sha256(jvm_jar.read_bytes()).hexdigest()
    if jar_digest != JVM_JAR_SHA256:
        raise RuntimeError(f"Sherpa JVM API JAR SHA-256 mismatch: {jar_digest}")
    verify_jvm_api(jvm_jar)

    gradle_libs = builder / "templates" / "gradle" / "libs"
    gradle_libs.mkdir(parents=True, exist_ok=True)
    native_aar = gradle_libs / f"sherpa-onnx-{SHERPA_VERSION}-native.aar"
    make_native_only_aar(aar, native_aar)
    shutil.copy2(jvm_jar, gradle_libs / jvm_jar.name)
    install_gradle_dependency(builder)

    model_archive = cache / "sherpa-onnx-vits-zh-ll.tar.bz2"
    download(MODEL_URL, model_archive)
    model_extract = cache / "model"
    if not (model_extract / "sherpa-onnx-vits-zh-ll" / "model.onnx").is_file():
        shutil.rmtree(model_extract, ignore_errors=True)
        extract_safe(model_archive, model_extract)
    model_source = model_extract / "sherpa-onnx-vits-zh-ll"
    required = ("model.onnx", "tokens.txt", "lexicon.txt", "date.fst", "phone.fst", "number.fst", "new_heteronym.fst")
    for name in required:
        p = model_source / name
        if not p.is_file() or p.stat().st_size == 0:
            raise RuntimeError(f"Offline TTS model file missing: {name}")
    if (model_source / "model.onnx").stat().st_size < 80 * 1024 * 1024:
        raise RuntimeError("Offline TTS model.onnx is smaller than the expected Chinese VITS model.")

    app_assets = builder / "source" / "effectcraft" / "assets" / "ae-tts" / "sherpa-onnx-vits-zh-ll"
    shutil.rmtree(app_assets, ignore_errors=True)
    shutil.copytree(model_source, app_assets)
    if not (app_assets / "model.onnx").is_file():
        raise RuntimeError("Offline model was not copied into Android packaged assets.")

    soundtouch_archive = cache / "soundtouch-android.tar.gz"
    download(SOUNDTOUCH_URL, soundtouch_archive)
    soundtouch_extract = cache / "soundtouch"
    if not list(soundtouch_extract.glob("*/src/main/cpp/soundtouch/CMakeLists.txt")):
        shutil.rmtree(soundtouch_extract, ignore_errors=True)
        extract_safe(soundtouch_archive, soundtouch_extract)
    candidates = list(soundtouch_extract.glob("*/src/main/cpp"))
    if not candidates:
        raise RuntimeError("SoundTouch source tree is missing.")
    cpp_source = candidates[0]
    with tempfile.TemporaryDirectory(prefix="ae-pitch-") as work:
        workdir = Path(work)
        cmake_source = workdir / "src"
        cmake_source.mkdir()
        shutil.copytree(cpp_source / "soundtouch", cmake_source / "soundtouch")
        (cmake_source / "CMakeLists.txt").write_text(PITCH_CMAKE, encoding="utf-8")
        (cmake_source / "AePitchShifter.cpp").write_text(PITCH_CPP, encoding="utf-8")
        ndk = find_ndk()
        build_dir = workdir / "build"
        subprocess.run([
            "cmake", "-S", str(cmake_source), "-B", str(build_dir),
            f"-DCMAKE_TOOLCHAIN_FILE={ndk / 'build/cmake/android.toolchain.cmake'}",
            "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-21",
            "-DCMAKE_BUILD_TYPE=Release",
        ], check=True)
        subprocess.run(["cmake", "--build", str(build_dir), "--config", "Release", "--target", "AePitchShifter", "-j2"], check=True)
        library = build_dir / "libAePitchShifter.so"
        if not library.is_file() or library.stat().st_size < 10_000:
            raise RuntimeError("The Android ARM64 pitch DSP did not produce a valid shared library.")
        install_extra_jni(builder, library)

    # Keep the exact LGPL source and the adapter code beside the shipped native library,
    # so the dynamically linked pitch processor remains rebuildable/replacable by the user.
    license_path = cpp_source.parent.parent.parent / "LICENSE.LGPL_2_1.txt"
    notice_dir = app_assets.parent / "licenses"
    notice_dir.mkdir(parents=True, exist_ok=True)
    if license_path.is_file():
        shutil.copy2(license_path, notice_dir / "SoundTouch-LGPL-2.1.txt")
    apache_license = cpp_source.parent.parent.parent / "LICENSE.APACHE_2_0.txt"
    if apache_license.is_file():
        shutil.copy2(apache_license, notice_dir / "SoundTouch-Android-Apache-2.0.txt")
    source_archive = notice_dir / "SoundTouch-Android-source.tar.gz"
    shutil.copy2(soundtouch_archive, source_archive)
    adapter_source = notice_dir / "AePitchShifter.cpp"
    adapter_source.write_text(PITCH_CPP, encoding="utf-8")
    cmake_source = notice_dir / "AePitchShifter-CMakeLists.txt"
    cmake_source.write_text(PITCH_CMAKE, encoding="utf-8")
    model_license_files = [p for p in app_assets.iterdir() if p.is_file() and p.name.lower() in ("license", "license.txt", "license.md", "model_license.txt")]
    if model_license_files:
        for model_license in model_license_files:
            shutil.copy2(model_license, notice_dir / f"Chinese-TTS-{model_license.name}")
    print("Bundled offline Chinese VITS TTS with the verified Sherpa-ONNX Java API JAR, Android ARM64 JNI libraries, and independent pitch DSP.")

if __name__ == "__main__":
    main()
