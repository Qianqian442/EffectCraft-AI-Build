from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "scripts" / "patch_absentmotion_home_import.py"

SOURCE = """internal fun HomeImportRow(assets: Boolean, onClick: (() -> Unit)?, modifier: Modifier = Modifier, onLink: (() -> Unit)? = null) {
    val link = onLink?.takeIf { !assets }
    Row(modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (onClick != null) HomeImportButton(HomeIcons.ImportFile, stringResource(if (assets) R.string.home_import_asset_row else R.string.home_import_project_row), Modifier.weight(1f), onClick)
        if (link != null) HomeImportButton(HomeIcons.Link, stringResource(R.string.home_import_link_row), Modifier.weight(1f), link)
    }
}
"""


class AbsentMotionHomeImportPatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(SOURCE, encoding="utf-8")
        (self.root / "LICENSE").write_text("license fixture", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_patch(self) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["ABSENTMOTION_DIR"] = str(self.root)
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )

    def test_removes_link_row_and_is_idempotent(self) -> None:
        first = self.run_patch()
        self.assertEqual(first.returncode, 0, first.stdout)
        patched = self.path.read_text(encoding="utf-8")
        self.assertIn("AE_AM_SINGLE_PROJECT_IMPORT_ENTRY_V1", patched)
        self.assertIn("HomeIcons.ImportFile", patched)
        self.assertIn("R.string.home_import_project_row", patched)
        self.assertIn("Modifier.fillMaxWidth()", patched)
        self.assertNotIn("R.string.home_import_link_row", patched)
        self.assertNotIn("HomeIcons.Link", patched)

        second = self.run_patch()
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertEqual(self.path.read_text(encoding="utf-8"), patched)

    def test_refuses_unknown_source_shape(self) -> None:
        self.path.write_text("internal fun HomeImportRow() = Unit\n", encoding="utf-8")
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Refusing a broad UI edit", result.stdout)


if __name__ == "__main__":
    unittest.main()
