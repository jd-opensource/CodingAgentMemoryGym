from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_training_configuration_and_export_modules_are_present():
    for name in (
        "verl/utils/qat/core.py",
        "verl/model_merger/__init__.py", "verl/model_merger/__main__.py",
        "verl/model_merger/base_model_merger.py", "verl/model_merger/fsdp_model_merger.py",
        "verl/model_merger/megatron_model_merger.py", "verl/model_merger/output_validation.py",
    ):
        assert (ROOT / name).is_file(), name


def test_data_and_runtime_assets_are_declared_for_distribution():
    manifest = (ROOT / "MANIFEST.in").read_text()
    assert "CITATION.cff" in manifest
    assert "recursive-include runtimes" in manifest
    assert any(line.startswith("recursive-include third_party") and "*.sh" in line for line in manifest.splitlines())
    ignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "core.*" not in ignore
    assert "core.[0-9]*" in ignore


def test_camp_iclr2027_citation_and_links_stay_consistent():
    openreview_url = "https://openreview.net/forum?id=wc1mFO47j4"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"[CAMP — Accepted at ICLR 2027]({openreview_url})" in readme
    assert "https://arxiv.org/abs/2609.34422" in readme
    assert "https://liruiluo.github.io/agentmemorygym/" in readme
    assert "https://arxiv.org/abs/2611.14009" in readme
    assert "https://liruiluo.github.io/agentmemorygym-v2/" in readme
    assert "@inproceedings{luo2027coding," in readme
    assert "booktitle={The Fifteenth International Conference on Learning Representations}" in readme
    assert f"url={{{openreview_url}}}" in readme
    assert "@article{luo2026campii," in readme

    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert citation["cff-version"] == "1.2.0"
    preferred = citation["preferred-citation"]
    assert preferred["type"] == "conference-paper"
    assert preferred["year"] == 2027
    assert preferred["url"] == openreview_url
    assert preferred["collection-title"] == "The Fifteenth International Conference on Learning Representations"
    assert len(preferred["authors"]) == 13
    assert len(citation["references"][0]["authors"]) == 13
