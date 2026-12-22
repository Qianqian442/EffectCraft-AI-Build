from __future__ import annotations

import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_reviewed_warp_and_transform_source_uniform_contracts():
    declarations = """
        uniform int mtAtivo;
        uniform vec2 mtCentro;
        uniform vec2 mtTam;
        uniform vec2 mtSaida;
        uniform int mtEspelhar;
        uniform float mtFase;
        uniform int mtFaseH;
    """
    assert MODULE.source_uniform_contract_supported("nova.effect.aewarp", declarations)
    assert MODULE.source_uniform_contract_supported("nova.effect.transform", declarations)


def test_reviewed_bcc_ripple_source_uniform_contract():
    declarations = """
        uniform float rpFase;
        uniform bool rpLuzAtiva;
        uniform float rpAspecto;
        uniform float rpAngEst;
    """
    assert MODULE.source_uniform_contract_supported("nova.effect.bccripple", declarations)


def test_source_uniform_contract_rejects_unreviewed_or_changed_uniforms():
    assert not MODULE.source_uniform_contract_supported(
        "nova.effect.aewarp",
        "uniform int mtAtivo; uniform samplerCube envTex;",
    )
    assert not MODULE.source_uniform_contract_supported(
        "nova.effect.bccripple",
        "uniform float rpFase; uniform bool rpLuzAtiva;",
    )
    assert not MODULE.source_uniform_contract_supported(
        "nova.effect.unreviewed",
        "uniform float privateValue;",
    )


def test_source_uniform_contract_ignores_comments():
    assert MODULE.source_uniform_contract_supported(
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
    )
