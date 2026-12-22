from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SourceUniformRuntimeContractTests(unittest.TestCase):
    def test_reviewed_warp_and_transform_source_uniform_contracts(self):
        declarations = """
            uniform int mtAtivo;
            uniform vec2 mtCentro;
            uniform vec2 mtTam;
            uniform vec2 mtSaida;
            uniform int mtEspelhar;
            uniform float mtFase;
            uniform int mtFaseH;
        """
        self.assertTrue(MODULE.source_uniform_contract_supported("nova.effect.aewarp", declarations))
        self.assertTrue(MODULE.source_uniform_contract_supported("nova.effect.transform", declarations))

    def test_reviewed_bcc_ripple_source_uniform_contract(self):
        declarations = """
            uniform float rpFase;
            uniform bool rpLuzAtiva;
            uniform float rpAspecto;
            uniform float rpAngEst;
        """
        self.assertTrue(MODULE.source_uniform_contract_supported("nova.effect.bccripple", declarations))

    def test_unreviewed_or_changed_uniforms_are_rejected(self):
        self.assertFalse(MODULE.source_uniform_contract_supported(
            "nova.effect.aewarp", "uniform int mtAtivo; uniform samplerCube envTex;"
        ))
        self.assertFalse(MODULE.source_uniform_contract_supported(
            "nova.effect.bccripple", "uniform float rpFase; uniform bool rpLuzAtiva;"
        ))
        self.assertFalse(MODULE.source_uniform_contract_supported(
            "nova.effect.unreviewed", "uniform float privateValue;"
        ))

    def test_comments_do_not_change_uniform_contract(self):
        self.assertTrue(MODULE.source_uniform_contract_supported(
            "nova.effect.aewarp",
            """
            // uniform samplerCube fakeCube;
            /* uniform float fakeValue; */
            uniform int mtAtivo;
            uniform vec2 mtCentro;
            uniform vec2 mtTam;
            uniform vec2 mtSaida;
            uniform int mtEspelhar;
            uniform float mtFase;
            uniform int mtFaseH;
            """,
        ))


if __name__ == "__main__":
    unittest.main()
