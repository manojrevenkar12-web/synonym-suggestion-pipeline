"""The pipeline never imports the simulated store or the lab (invariant 1 in AGENTS.md)."""

import ast
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ssp"


def imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
    return out


def test_pipeline_never_imports_the_world():
    offenders = []
    for f in [*(SRC / "pipeline").rglob("*.py"), SRC / "engine.py"]:
        bad = [m for m in imports(f) if m.startswith(("ssp.store", "ssp.lab"))]
        if bad:
            offenders.append(f"{f.relative_to(SRC)}: {bad}")
    assert offenders == []


def test_every_design_is_configured():
    cfg = yaml.safe_load((ROOT / "configs" / "pipeline.yml").read_text())
    for name in (cfg["baseline"], cfg["proposed"], "no_synonyms", "oracle", "typed"):
        assert name in cfg["designs"]


def test_claims_reference_known_roots():
    claims = yaml.safe_load((ROOT / "configs" / "claims.yml").read_text())["claims"]
    assert len({c["id"] for c in claims}) == len(claims)
    for c in claims:
        assert any(root in c["check"] for root in ("design.", "cmp.", "captured"))


def test_readme_is_generated():
    text = (ROOT / "README.md").read_text() if (ROOT / "README.md").exists() else ""
    if text:
        assert "{{" not in text, "README.md has an unfilled template variable"
