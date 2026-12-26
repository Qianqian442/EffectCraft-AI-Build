#!/usr/bin/env python3
"""Regression tests for the Android account photo-picker patch generator."""
from pathlib import Path
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_account_avatar_picker as patch


def write(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_rfd_kind_and_async_entrypoint_are_added_once():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = """#[derive(Clone, Debug)]
pub enum Kind {
    Open { multiple: bool },
    /// Where to save one file, with the dialog's suggested file name.
    Save(String),
}
"""
        path = write(root, "src/artcraft_saf.rs", source)
        patch.patch_rfd(root)
        first = path.read_text(encoding="utf-8")
        assert "    Image," in first
        assert "pub async fn pick_image() -> Option<Vec<PathBuf>>" in first
        patch.patch_rfd(root)
        assert path.read_text(encoding="utf-8") == first


def test_generated_launcher_routes_async_and_blocking_image_requests():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        template = """RFD_SAF_SETUP = '''
            rfd::artcraft_saf::Kind::Open { multiple } => launcher_bridge.request_open(id, multiple).is_ok(),
            rfd::artcraft_saf::Kind::Folder => blocking_bridge.pick_folder_blocking(id, saf::PICK_TIMEOUT),
'''
"""
        path = write(root, "lib/launcher_generator.py", template)
        patch.patch_build_common(root)
        first = path.read_text(encoding="utf-8")
        assert "Kind::Image => launcher_bridge.request_image(id).is_ok()" in first
        assert "blocking_bridge.pick_image_blocking(id, saf::PICK_TIMEOUT)" in first
        assert "blocking_state.mirror.track(id, path)" in first
        patch.patch_build_common(root)
        assert path.read_text(encoding="utf-8") == first


def test_rust_bridge_adds_image_request_and_worker_picker():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = """impl SafBridge {
        pub fn request_save(&self, id: u64, name: &str) -> Result<(), String> {
            Ok(())
        }
}
"""
        path = write(root, "templates/android/saf_bridge.rs", source)
        patch.patch_saf_bridge(root)
        first = path.read_text(encoding="utf-8")
        assert "pub fn request_image(&self, id: u64)" in first
        assert "pub fn pick_image_blocking(&self, id: u64, timeout: Duration)" in first
        patch.patch_saf_bridge(root)
        assert path.read_text(encoding="utf-8") == first


def test_java_photo_picker_has_android_13_and_legacy_routes():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = """import android.provider.OpenableColumns;
    private static final int REQ_FOLDER = 0x5046;
    public void safRequestSave(long id, String suggestedName) {
        runOnUiThread(() -> {});
    }
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode != REQ_OPEN && requestCode != REQ_SAVE && requestCode != REQ_FOLDER) return;
        final long id = boxedId;
        final String kind = requestCode == REQ_OPEN ? "open" : requestCode == REQ_SAVE ? "save" : "folder";
                JSONObject result = base(id, "open", "ok");
                result.put("paths", paths);
                results.offer(result.toString());
            } catch (Exception e) {
                enqueueError(id, "open", e.toString());
"""
        path = write(root, "templates/android/SafActivity.java", source)
        patch.patch_java(root)
        first = path.read_text(encoding="utf-8")
        assert "MediaStore.ACTION_PICK_IMAGES" in first
        assert "Build.VERSION.SDK_INT >= 33" in first
        assert "Intent.ACTION_GET_CONTENT" in first
        assert "REQ_IMAGE" in first
        assert 'requestCode == REQ_IMAGE ? "image"' in first
        assert 'base(id, kind, "ok")' in first
        patch.patch_java(root)
        assert path.read_text(encoding="utf-8") == first


if __name__ == "__main__":
    tests = [
        test_rfd_kind_and_async_entrypoint_are_added_once,
        test_generated_launcher_routes_async_and_blocking_image_requests,
        test_rust_bridge_adds_image_request_and_worker_picker,
        test_java_photo_picker_has_android_13_and_legacy_routes,
    ]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"Passed {len(tests)} avatar photo-picker patch tests.")
