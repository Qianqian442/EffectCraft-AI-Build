import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("inspect_adobe_ae_native_pe.py")
SPEC = importlib.util.spec_from_file_location("inspect_adobe_ae_native_pe", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def make_minimal_pe(machine=0x8664, magic=0x20B):
    data = bytearray(528)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    coff = 0x84
    struct.pack_into("<HHIIIHH", data, coff, machine, 1, 0, 0, 0, 112 if magic == 0x20B else 96, 0)
    optional = coff + 20
    struct.pack_into("<H", data, optional, magic)
    # A small x86/x64 DLL with one executable section and a bounded PiPL marker.
    struct.pack_into("<H", data, coff + 18, 0x2002)  # executable image + DLL
    struct.pack_into("<I", data, optional + 16, 0x1000)
    number_offset = optional + (108 if magic == 0x20B else 92)
    struct.pack_into("<I", data, number_offset, 0)
    section = optional + (112 if magic == 0x20B else 96)
    data[section:section + 8] = b".text\0\0\0"
    struct.pack_into("<IIII", data, section + 8, 16, 0x1000, 16, 0x200)
    struct.pack_into("<I", data, section + 36, 0x60000020)  # code + execute + read
    data[0x200:0x210] = b"PiPL\0EffectMain\0"
    return bytes(data)


class AdobeAeNativePeTests(unittest.TestCase):
    def test_inspects_x64_pe_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Glow.aex"
            path.write_bytes(make_minimal_pe())
            result = MODULE.inspect_pe(path)
            self.assertEqual(result["format"], "PE")
            self.assertEqual(result["machine"], "x86_64")
            self.assertEqual(result["bitness"], 64)
            self.assertFalse(result["execution_performed"])
            self.assertEqual(result["compatibility_status"], "static_analysis_only")
            self.assertTrue(result["is_dll"])
            self.assertTrue(result["has_executable_code"])
            self.assertTrue(result["likely_ae_plugin"])
            self.assertEqual(result["structural_status"], "candidate_for_deeper_host_analysis")

    def test_inspects_x86_pe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Legacy.aex"
            path.write_bytes(make_minimal_pe(0x014C, 0x10B))
            result = MODULE.inspect_pe(path)
            self.assertEqual(result["machine"], "x86")
            self.assertEqual(result["bitness"], 32)
            self.assertTrue(result["machine_bitness_matches"])
            self.assertTrue(result["likely_ae_plugin"])

    def test_rejects_non_pe_and_truncated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.aex"
            path.write_bytes(b"not a PE")
            result = MODULE.inspect_pe(path)
            self.assertIn("error", result)


    def test_metadata_only_aex_is_not_misclassified_as_a_plugin(self):
        data = bytearray(make_minimal_pe())
        optional = 0x98
        section = optional + 112
        data[section:section + 8] = b".rdata".ljust(8, b"\0")
        struct.pack_into("<I", data, optional + 16, 0)
        struct.pack_into("<I", data, section + 36, 0x40000040)  # initialized data + read only
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "MetadataOnly.aex"
            path.write_bytes(data)
            result = MODULE.inspect_pe(path)
            self.assertTrue(result["pipl_strings"])
            self.assertTrue(result["is_dll"])
            self.assertFalse(result["has_executable_code"])
            self.assertFalse(result["loadable_native_dll_candidate"])
            self.assertFalse(result["likely_ae_plugin"])
            self.assertEqual(result["structural_status"], "metadata_only_or_incomplete")
            self.assertTrue(any("No file-backed executable/code section" in item for item in result["warnings"]))

    def test_rejects_machine_bitness_mismatch_as_loadable_candidate(self):
        data = bytearray(make_minimal_pe(0x014C, 0x20B))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Mismatched.aex"
            path.write_bytes(data)
            result = MODULE.inspect_pe(path)
            self.assertFalse(result["machine_bitness_matches"])
            self.assertFalse(result["loadable_native_dll_candidate"])
            self.assertFalse(result["likely_ae_plugin"])

    def test_rejects_oversized_binary_before_reading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "oversized.aex"
            with path.open("wb") as handle:
                handle.truncate(MODULE.MAX_FILE_BYTES + 1)
            with self.assertRaises(MODULE.PEError):
                MODULE.inspect_pe(path)


if __name__ == "__main__":
    unittest.main()
