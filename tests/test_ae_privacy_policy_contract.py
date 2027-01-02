from __future__ import annotations
import importlib.util
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
AGREEMENT = load(".github/scripts/add_ae_user_agreement.py", "ae_agreement")
PREP = load(".github/scripts/prepare_native_layout_aars.py", "ae_aars")

class AePrivacyPolicyContractTests(unittest.TestCase):
    def test_documents_match_first_run_strings(self):
        agreement_doc = (ROOT / "docs/AE_USER_AGREEMENT.md").read_text(encoding="utf-8")
        privacy_doc = (ROOT / "docs/AE_PRIVACY_POLICY.md").read_text(encoding="utf-8")
        agreement = AGREEMENT.HELPER.split('const AE_USER_AGREEMENT_TEXT: &str = r#"',1)[1].split('"#;',1)[0]
        privacy = AGREEMENT.HELPER.split('const AE_PRIVACY_POLICY_TEXT: &str = r#"',1)[1].split('"#;',1)[0]
        self.assertIn(agreement, agreement_doc)
        self.assertIn(privacy, privacy_doc)
    def test_kdf_values_match_worker(self):
        for file in ("cloudflare-worker/src/password_crypto_hub.js","cloudflare-worker/src/account_session_hub.js"):
            source=(ROOT/file).read_text(encoding="utf-8")
            self.assertIn("PASSWORD_ITERATIONS = 100000",source)
            self.assertIn("SUPPORTED_PASSWORD_ITERATIONS = new Set([100000, 210000])",source)
        self.assertIn("100,000 次迭代",AGREEMENT.HELPER)
        self.assertIn("210,000 次迭代",AGREEMENT.HELPER)
    def test_external_model_font_and_search_services_are_disclosed(self):
        for term in ("GitHub Releases","Hugging Face","hf-mirror.com","Google Fonts","Wikimedia Commons","NASA","Internet Archive","Unsplash"):
            self.assertIn(term,AGREEMENT.HELPER)
    def test_local_network_permission_is_removed_by_am_manifest_transform(self):
        android="{http://schemas.android.com/apk/res/android}"
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"AndroidManifest.xml"
            path.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
<uses-permission android:name="android.permission.INTERNET"/>
<uses-permission android:name="android.permission.ACCESS_LOCAL_NETWORK"/>
<uses-permission android:name="android.permission.CAMERA"/>
<uses-permission android:name="android.permission.RECORD_AUDIO"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE"/>
<application android:theme="@android:style/Theme.DeviceDefault.NoActionBar"><activity android:name="app.absentmotion.MainActivity"/></application></manifest>''',encoding="utf-8")
            PREP.patch_manifest(path,"app.absentmotion.MainActivity",False)
            permissions={n.attrib.get(android+"name") for n in ET.parse(path).getroot().findall("uses-permission")}
            self.assertIn("android.permission.INTERNET",permissions)
            for item in ("android.permission.ACCESS_LOCAL_NETWORK","android.permission.CAMERA","android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE_MICROPHONE"):
                self.assertNotIn(item,permissions)
    def test_build_verifiers_reject_local_network_permission(self):
        for file in (".github/scripts/verify_native_layout_aars.py",".github/scripts/verify_native_layout_apk.py"):
            self.assertIn('"android.permission.ACCESS_LOCAL_NETWORK"',(ROOT/file).read_text(encoding="utf-8"))
    def test_pillow_is_installed_before_adapter_test(self):
        source=(ROOT/".github/workflows/build-effectcraft-ai.yml").read_text(encoding="utf-8")
        self.assertLess(source.index("name: Install Python image dependency"),source.index("python3 -m unittest discover -s build-assets/tests -p 'test_nova_*_adapter.py' -v"))

if __name__ == "__main__":
    unittest.main()
