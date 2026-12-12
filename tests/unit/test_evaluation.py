"""Consumer contract for the five CAMP-II panels. No services or downloads required."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from camg import configure, evaluate, hub, prepare
from camg.hub import DATA, ENVIRONMENTS


def load(path):
    return json.loads((DATA / path).read_text())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_panel_identities_and_index_spaces():
    rows = evaluate.test_rows()
    assert Counter(r["environment"] for r in rows) == dict.fromkeys(ENVIRONMENTS, 128)
    assert len({(r["environment"], r["task_id"]) for r in rows}) == 640
    by_env = {name: evaluate.test_rows(name) for name in ENVIRONMENTS}
    heldout = load("coding/heldout_ids.json")
    assert len(heldout) == len(set(heldout)) == 933
    assert set(heldout).isdisjoint(load("coding/train_ids.json"))
    assert all(heldout[r["data_idx"]] == r["task_id"] for r in by_env["coding"])
    assert load("coding/heldout_manifest.json")["selection"]["sha256"] == prepare.sha256(DATA / "coding/heldout_ids.json")
    images = load("coding/heldout_images.json")["images"]
    image_names = {i["image"] for i in images}
    required = {"swebench/swesmith.x86_64." + ".".join(key.split(".")[:2]).replace("__", "_1776_")
                for key in heldout}
    assert len(images) == 10 and image_names == required
    assert image_names.isdisjoint(i["image"] for i in load("coding/images.json")["images"])
    assert len({i["digest"] for i in images}) == 10
    om = load("autoresearch/heldout.json")["records"]
    assert all(om[r["data_idx"]]["task_id"] == r["task_id"] for r in by_env["autoresearch"])
    assert len({om[r["data_idx"]]["source_family"] for r in by_env["autoresearch"]}) == 128
    available = {r["task_id"] for r in load("autoresearch/acquisition.json") if r["package"]}
    assert sum(r["task_id"] in available for r in by_env["autoresearch"]) == 88
    schedule = lines(DATA / "train_schedule.jsonl")
    general = lines(DATA / "general/tasks.jsonl")
    used = {r["data_idx"] for r in schedule if r["route_id"] == "agentgeneral"}
    assert [r["data_idx"] for r in by_env["general"]] == sorted(set(range(925)) - used)
    assert all(general[r["data_idx"]]["extra_info"]["instance_id"] == r["task_id"] for r in by_env["general"])
    visual = lines(DATA / "visual/test_tasks.jsonl")
    assert [r["task_id"] for r in by_env["visual"]] == [r["extra_info"]["instance_id"] for r in visual]
    assert not {r["task_id"] for r in by_env["visual"]} & {
        r["extra_info"]["instance_id"] for r in lines(DATA / "visual/tasks.jsonl")}
    shop = {r["data_idx"] for r in by_env["shop"]}
    assert all((i ^ 1) in shop for i in shop)
    assert not shop & {r["data_idx"] for r in schedule[:6400] if r["route_id"] == "webshop"}
    assert shop & {r["data_idx"] for r in schedule if r["route_id"] == "webshop"} == {2224, 2225}
    assert all(r["task_id"] == f"agentmemory_{r['data_idx']}" for r in by_env["shop"])


def test_test_deployment_keeps_full_index_spaces(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    deployment = json.loads((root / "deployment.example.json").read_text())
    for rel in ("coding/heldout_manifest.json", "coding/heldout_images.json", "coding/heldout_ids.json",
                "autoresearch/heldout.json", "autoresearch/grader.json"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        shutil.copyfile(DATA / rel, tmp_path / rel)
    for name in ("rg", "public_runner.py", "private_runner.py", "artifact-lock.json"):
        (tmp_path / name).write_text("fixture")
    deployment.update(data_root=str(tmp_path), state_root=str(tmp_path / "state"), ripgrep_binary=str(tmp_path / "rg"))
    deployment["autoresearch"]["runtime_directory"] = str(tmp_path)
    (tmp_path / "deployment.json").write_text(json.dumps(deployment))
    prepare.prepare_mimo(SimpleNamespace(output=tmp_path / "visual", environment="visual"))
    assert pq.read_table(tmp_path / "visual/test.parquet").to_pylist() == lines(DATA / "visual/test_tasks.jsonl")
    (tmp_path / "general").mkdir()
    table = pa.Table.from_pylist(lines(DATA / "general/tasks.jsonl"))
    pq.write_table(table, tmp_path / "general/tasks.parquet")
    monkeypatch.setattr(configure, "revision", lambda: "a" * 40)
    out = tmp_path / "service"
    args = ["--deployment", str(tmp_path / "deployment.json"), "--output", str(out)]
    configure.main(args + ["--split", "test"])
    def settings(name):
        return json.loads((out / f"{name}.json").read_text())["settings"]
    assert settings("shop")["AGENTMEMORY_SPLIT"] == "train"
    assert settings("shop")["AGENTMEMORY_PROCEDURAL_PROVIDER_MODE"] == "reseeded_stream"
    assert settings("coding")["SWESMITH_DATASET_MANIFEST"].endswith("/coding/heldout_manifest.json")
    assert settings("coding")["SWESMITH_IMAGE_MANIFEST"].endswith("/coding/heldout_images.json")
    assert settings("general")["AGENTGENERAL_PARQUET"].endswith("/general/tasks.parquet")
    assert settings("visual")["WEBDEV_PARQUET"].endswith("/visual/test.parquet")
    assert settings("autoresearch")["OPENMLE_FAST_MANIFEST_ROLE"] == "heldout"
    routes = json.loads((out / "routes.json").read_text())["routes"]
    om = next(r["client"] for r in routes if r["route_id"] == "openmle_fast")
    assert om["expected_role"] == "heldout"
    assert om["expected_manifest_sha256"] == prepare.sha256(DATA / "autoresearch/heldout.json")
    bound = lines(out / "test_schedule.jsonl")
    assert [r["task_id"] for r in bound] == [r["task_id"] for r in evaluate.test_rows()]
    digest = prepare.sha256(out / "routes.json")
    assert all(r["extra_info"]["route_registry_sha256"] == digest for r in bound)
    with pytest.raises(SystemExit):
        configure.main(args)
    shutil.copyfile(tmp_path / "visual/tasks.parquet", tmp_path / "visual/test.parquet")
    with pytest.raises(ValueError, match="visual"):
        configure.verify_test_inputs(tmp_path)


def test_pinned_test_only_download_and_verification(tmp_path, monkeypatch):
    paths = ("tasks/coding/test.parquet", "metadata/coding/test.json")
    subset = load("coding/test.json")
    sink = pa.BufferOutputStream()
    pq.write_table(pa.Table.from_pylist(subset), sink)
    payload = {paths[0]: sink.getvalue().to_pybytes(), paths[1]: (DATA / "coding/test.json").read_bytes()}
    def digest(b):
        return hashlib.sha256(b).hexdigest()
    manifest = {"files": {k: {"size": len(b), "sha256": digest(b)} for k, b in payload.items()}}
    payload["manifest.json"] = json.dumps(manifest).encode()
    spec = {"repo_id": "owner/repo", "revision": "c" * 40, "manifest_sha256": digest(payload["manifest.json"])}
    monkeypatch.setattr(hub, "release_spec", lambda: spec)
    monkeypatch.setattr(evaluate, "release_spec", lambda: spec)
    def download(repo, name, **kwargs):
        assert repo == spec["repo_id"] and kwargs["revision"] == spec["revision"]
        path = Path(kwargs["local_dir"]) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload[name])
        return path
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=download, snapshot_download=None))
    path = hub.download_dataset(tmp_path, "coding", test_only=True)
    evaluate.verify_tables(path, "coding")
    assert (path / paths[1]).read_bytes() == payload[paths[1]]
    (path / paths[0]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="size"):
        evaluate.verify_tables(path, "coding")


def test_complete_grades_and_validation(tmp_path):
    rows = evaluate.test_rows()
    result = tmp_path / "grades.jsonl"
    grades = [dict(r, score=0.5 if r["environment"] == "visual" else 1) for r in rows]
    def write(subset):
        result.write_text("".join(json.dumps(r) + "\n" for r in reversed(subset)))
    write(grades)
    evaluate.main(["--output", str(tmp_path), "--results", str(result)])
    assert lines(tmp_path / "test_schedule.jsonl") == rows
    metrics = json.loads((tmp_path / "metrics.json").read_text())
    assert metrics["n"] == 640 and metrics["macro_percent"] == 90
    assert metrics["environments"]["visual"] == {"n": 128, "percent": 50}
    for bad in (grades[:-1], grades + grades[:1], [dict(grades[0], task_id="unknown")],
                [dict(grades[0], data_idx=0)], [dict(grades[0], score=0.1)], [dict(grades[0], score=True)],
                [dict(grades[-1], score=float("nan"))], [dict(grades[-1], score=1.1)]):
        write(bad)
        with pytest.raises(ValueError):
            evaluate.score_results(rows, result)
