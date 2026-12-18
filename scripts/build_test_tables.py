"""Build the five public test tables from verified CAMG-II originals and frozen IDs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from camg.evaluate import test_rows
from camg.hub import DATA, ENVIRONMENTS, release_spec, verify_file
from camg.prepare import checked_bytes, sha256

# Earlier releases stored the service index under tasks/. Resolve only from a
# verified manifest, never from stale files left in an existing download directory.
LEGACY_MANIFESTS = {
    "6bae3da0129143317d79e4e31e7a83b74d40fc89d3097fa75c651a27f065b16b",  # v1.0
    "bc216b9dc42de8bbe6aa0a70a24b363a6fcd968cca4eed16916e9aac6db9468c",  # v1.1
}
SUPPORTED_MANIFESTS = {
    "9737883550d4b09e35ea0906391918ef864339d8b885cbbbbd20516968fdf4d7",  # v1.2
}
SOURCE_SPLITS = {"shop": "train", "coding": "train", "general": "pool", "visual": "pool"}


def source_table(env, legacy):
    if env == "autoresearch":
        root = "tasks" if legacy else "metadata"
        return f"{root}/autoresearch/heldout.parquet"
    return f"tasks/{env}/{SOURCE_SPLITS[env]}.parquet"


def serialize(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def coding_inputs(source, files, wanted):
    # Keep reference patches and grading tests out of the test table.
    found = {}
    for i in range(11):
        name = f"assets/coding/data/train-{i:05d}-of-00011.parquet"
        verify_file(source / name, files[name])
        columns = ["instance_id", "repo", "image_name", "problem_statement"]
        for batch in pq.ParquetFile(source / name).iter_batches(columns=columns, batch_size=512):
            for r in batch.to_pylist():
                key = r["instance_id"]
                if key in wanted:
                    if key in found:
                        raise ValueError(f"Duplicate SWE-smith instance: {key}")
                    found[key] = r
    if set(found) != wanted:
        raise ValueError("SWE-smith selection differs from source shards")
    return found


def build(source, output):
    manifest = source / "manifest.json"
    digest = sha256(manifest)
    if digest not in LEGACY_MANIFESTS and digest not in SUPPORTED_MANIFESTS and digest != release_spec()["manifest_sha256"]:
        raise ValueError("Source manifest does not match the pinned release or a supported earlier release")
    files = json.loads(manifest.read_text())["files"]
    for env in ENVIRONMENTS:
        rel = source_table(env, digest in LEGACY_MANIFESTS)
        verify_file(source / rel, files[rel])
        table = pq.ParquetFile(source / rel).read()
        rows = table.to_pylist()
        panel = test_rows(env)
        if env == "coding":
            coding = coding_inputs(source, files, {r["task_id"] for r in panel})
        if env == "visual":
            spec = json.loads((DATA / "visual/test_source.json").read_text())
            content = checked_bytes(DATA / "visual/test_tasks.jsonl", spec["sha256"])
            visual = [json.loads(line) for line in content.splitlines()]
        result = []
        for entry in panel:
            idx, task = entry["data_idx"], entry["task_id"]
            if env in ("general", "autoresearch"):
                item = rows[idx]
            else:
                item = {"task_id": task, "data_idx": idx, "source": rows[0]["source"],
                        "license": rows[0]["license"]}
                if env == "shop":
                    record = dict(json.loads(rows[0]["record_json"]), data_idx=idx)
                    item["prompt"] = ""
                elif env == "coding":
                    record = coding[task]
                    item["prompt"] = record["problem_statement"]
                else:
                    record = visual[idx]
                    if record["extra_info"]["instance_id"] != task:
                        raise ValueError(f"Visual index changed: {idx}")
                    item["prompt"] = record["prompt"][0]["content"]
                item["record_json"] = serialize(record)
            if (item["task_id"], item["data_idx"]) != (task, idx):
                raise ValueError(f"{env} task mismatch at {idx}")
            result.append(item)
        dest = output / f"tasks/{env}/test.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(result, schema=table.schema), dest, compression="zstd")
        if pq.ParquetFile(dest).read().to_pylist() != result:
            raise ValueError(f"Parquet round-trip failed: {env}")
        print(f"{env}: {len(result)} tasks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Verified original CAMG-II download")
    parser.add_argument("--output", type=Path, required=True, help="Separate staging directory")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Build into a separate staging directory")
    build(args.source, args.output)
