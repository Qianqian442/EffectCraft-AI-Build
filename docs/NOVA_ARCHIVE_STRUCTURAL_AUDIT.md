# PR #106 Nova archive structural audit — 2026-12-15

This report records the read-only GitHub Actions audit of the archive on branch `Qianqian442-patch-1`. It is not an integration approval.

## Verified archive identity

- Repository: `Qianqian442/EffectCraft-AI-Build`
- Pull request: #106
- Branch: `Qianqian442-patch-1`
- Path: `vendor/nova-effects-source/Nova效果库-完整提取.zip`
- Size: 10,658,447 bytes
- SHA-256: `a20ea3c83415473e8b56ef72cfdba46635e42000a2276d3df86ac0721a8a9e32`
- ZIP entries: 4,463 (4,445 files)
- ZIP CRC test: passed

The Library copy previously inspected is a different byte sequence: 10,657,959 bytes, SHA-256 `e95dfccd2ee00cdfe5d220af39d39444ba42700d3c3488540c0ef9ed24503807`. Do not treat those two archives as byte-identical.

## Structural results for the PR archive

| Check | Result |
|---|---:|
| Catalog entries | 1,997 |
| Unique catalog IDs | 1,997 |
| XML effect files | 1,997 |
| XML parse errors | 0 |
| Catalog parameter definitions (README / prior manifest) | 17,359 |
| XML control elements counted by the audit's limited tag set | 16,743 |
| JavaScript files | 104 |
| Shader files | 1,997 |
| Runtime shader files | 128 |
| XML files with explicit decompilation/provenance markers | 271 |
| Unresolved path-like asset references | 582 |

## Integration and redistribution gate

- A `LICENSE` file is present, but this audit cannot establish that its MIT notice covers every third-party source, shader, script, or asset in the archive.
- The README describes APK extraction; 271 XML files contain explicit decompilation/provenance markers. Some XML comments refer to NodeVideo / Unity bundle decompilation.
- Therefore the archive is classified as `MIXED_OR_UNVERIFIED`. Do not bulk-copy or redistribute its shader/script/assets into Ae until per-file origin and redistribution rights are documented.
- Catalog/XML presence does not establish that an effect runs. The audit did not compile GLSL, execute JavaScript, implement native stages, validate multipass texture flow, embed an APK, or run Android device tests.

## Work committed by this PR update

- `tools/audit_nova_effect_archive.py`: read-only inventory/provenance audit.
- `.github/workflows/nova-archive-audit.yml`: PR CI that produces a JSON audit artifact.
- GitHub Actions audit run: https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/49350823638

**Status: archive structurally valid; effects not imported; runtime validation not performed; per-file licensing review remains required.**
