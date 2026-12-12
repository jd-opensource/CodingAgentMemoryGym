"""Export the fixed CAMG-II evaluation schedule, verify test tables or score results."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import mean

from .hub import DATA, ENVIRONMENTS, verify_file, release_spec
from .prepare import sha256, write_json

ROUTES = {"shop": "webshop", "coding": "swesmith", "autoresearch": "openmle_fast",
          "general": "agentgeneral", "visual": "webdev"}


def test_rows(environment: str = "all") -> list[dict]:
    """data_idx is a service reset index, not the row number in test.parquet."""
    rows = []
    for name in ENVIRONMENTS if environment == "all" else (environment,):
        if name not in ROUTES:
            raise ValueError(f"Unknown environment: {name}")
        panel = json.loads((DATA / name / "test.json").read_text())
        if len(panel) != 128:
            raise ValueError(f"Expected 128 {name} tasks")
        ids, indices = set(), set()
        for entry in panel:
            task, idx = entry["task_id"], entry["data_idx"]
            if (not isinstance(task, str) or not task.strip() or task in ids
                    or type(idx) is not int or idx < 0 or idx in indices):
                raise ValueError(f"Missing, invalid or duplicate {name} task identity")
            ids.add(task)
            indices.add(idx)
            rows.append({"environment": name, "route_id": ROUTES[name], "split": "test",
                         "task_id": task, "data_idx": idx})
    return rows


def verify_tables(root: Path, environment: str) -> None:
    """Verify a local subset or a full checkout, including the pinned release hash."""
    import pyarrow.parquet as pq

    manifest = root / "manifest.json"
    if sha256(manifest) != release_spec()["manifest_sha256"]:
        raise ValueError("Dataset manifest does not match this code revision")
    files = json.loads(manifest.read_text())["files"]
    for name in ENVIRONMENTS if environment == "all" else (environment,):
        rel = f"tasks/{name}/test.parquet"
        verify_file(root / rel, files[rel])
        actual = pq.ParquetFile(root / rel).read(columns=["task_id", "data_idx"]).to_pylist()
        expected = [{"task_id": r["task_id"], "data_idx": r["data_idx"]} for r in test_rows(name)]
        if actual != expected:
            raise ValueError(f"Test identity or order mismatch: {name}")


def score_results(rows: list[dict], results: Path) -> dict:
    """Require one unambiguous, already graded result per selected identity."""
    expected = {(r["environment"], r["task_id"]): r["data_idx"] for r in rows}
    scores = {}
    for line_no, line in enumerate(results.read_text().splitlines(), 1):
        result = json.loads(line)
        key = result["environment"], result["task_id"]
        if key not in expected or key in scores:
            raise ValueError(f"Unexpected or duplicate result at line {line_no}: {key}")
        if "data_idx" in result and (type(result["data_idx"]) is not int or result["data_idx"] != expected[key]):
            raise ValueError(f"Wrong reset index for {key}")
        value = result["score"]
        if (type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1
                or (key[0] != "visual" and value not in (0, 1))):
            raise ValueError(f"Invalid native score for {key}")
        scores[key] = value
    if len(scores) != len(expected):
        raise ValueError(f"Incomplete results: {len(scores)} of {len(expected)} tasks")
    by_env = {}
    for name in dict.fromkeys(r["environment"] for r in rows):
        values = [v for (env, _), v in scores.items() if env == name]
        by_env[name] = {"n": len(values), "percent": 100 * mean(values)}
    return {"environments": by_env, "n": len(scores),
            "macro_percent": mean(r["percent"] for r in by_env.values())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=(*ENVIRONMENTS, "all"), default="all")
    parser.add_argument("--output", type=Path, required=True, help="Output directory")
    parser.add_argument("--dataset", type=Path, help="Verify a downloaded CAMG-II directory")
    parser.add_argument("--results", type=Path, help="Score a complete graded JSONL file")
    args = parser.parse_args(argv)
    rows = test_rows(args.environment)
    if args.dataset:
        verify_tables(args.dataset, args.environment)
    metrics = score_results(rows, args.results) if args.results else None
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / "test_schedule.jsonl"
    if (args.output / "configuration.json").exists() or (args.output / "train_schedule.jsonl").exists():
        parser.error("Use an output directory separate from the service configuration")
    metrics_path = args.output / "metrics.json"
    if args.results and args.results.resolve() in (path.resolve(), metrics_path.resolve()):
        parser.error("Do not overwrite the input results")
    if metrics_path.exists() and not args.results:
        parser.error("Choose a fresh output directory to avoid mixing schedules with old metrics")
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(rows)} test tasks -> {path}")
    if metrics is not None:
        write_json(metrics_path, metrics)
        print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
