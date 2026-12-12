# Evaluate on CAMG-II

[CAMP-II](https://arxiv.org/abs/2611.14009) evaluates **128 fixed tasks in each of five environments (640 total)**. Every configuration of [CAMG-II on Hugging Face](https://huggingface.co/datasets/LiruiLuo/CAMG-II) has a `test` split. Use the split as published. Sampling 128 rows from a training or held-out pool gives a different benchmark.

## Get the tasks

```python
# pip install datasets
from datasets import load_dataset

coding = load_dataset("LiruiLuo/CAMG-II", "coding", split="test")
assert len(coding) == 128
print(coding[0]["task_id"], coding[0]["data_idx"], coding[0]["prompt"])
```

Replace `coding` with `shop`, `autoresearch`, `general` or `visual`. Each row has `task_id`, `data_idx`, `prompt`, `record_json`, `source` and `license`. For just the ordered IDs, see [Coding test.json](https://huggingface.co/datasets/LiruiLuo/CAMG-II/blob/main/metadata/coding/test.json) or `camg/data/<environment>/test.json` in this repository.

The [v1.1 release](https://huggingface.co/datasets/LiruiLuo/CAMG-II/tree/v1.1) adds the test splits. The following commands use the exact revision in [hub.json](../camg/data/hub.json), check the release manifest, and compare every ID and index in order. They do not download the environment assets.

```bash
python -m pip install -e '.[data]'
python -m camg.download --test-only --output downloads/test
python -m camg.evaluate --dataset downloads/test --output outputs/eval
```

Add `--environment coding` to **both** commands for just Coding. Without `--dataset`, `camg.evaluate` exports the packaged schedule offline. Each line of `test_schedule.jsonl` includes `environment`, `route_id`, `split`, `task_id` and `data_idx`. This command exports tasks and aggregates supplied grades; it does not launch a model or a judge.

## Resolve each task in the service

Use `(environment, task_id)` as the result key. Pass `data_idx` unchanged to the corresponding reset call. It identifies a task **within the service input below** and generally differs from its row number in the test table.

| Environment | Test service input and index convention |
| --- | --- |
| [Coding](https://huggingface.co/datasets/LiruiLuo/CAMG-II/tree/main/tasks/coding) | `coding/heldout_manifest.json` selects 933 SWE-smith instances in shard order. The 128 indices address this selection, not the 3,768 training instances. The public test table omits reference patches and tests. |
| Shop | 128 procedural indices in 64 pairs. Use the reseeded stream, start orbit 0, generator and price seeds 233. Keep `AGENTMEMORY_SPLIT=train`: it names the generator stream, not the reporting split. An empty prompt is intentional. Do not truncate or reduce indices modulo 6,400. |
| AutoResearch | `autoresearch/heldout.json` has 169 rows. The panel uses 128 of them, one per selected source family. Of these, 88 have ready-made archives and 40 require [upstream reconstruction](data.md#2-autoresearch). |
| General | Keep all 925 rows in `general/tasks.parquet`. The 128 test indices are exactly those absent from the 797 distinct General rows used for training. |
| Visual | Use the separately prepared `visual/test.parquet` (128 rows indexed 0–127), not the 500-row training pool. The [selection and source hashes](../camg/data/visual/test_source.json) document how to recover these prompts. |

The original training tables and 12,800-entry schedule are unchanged. The default 100 updates use the first 6,400 schedule entries (all environments combined). No Shop test index occurs in that prefix. Two indices, 2224 and 2225, also occur in the Shop generator table and later in the longer schedule. Check for overlap before extending training. Do not train on the entire General pool.

## Configure and run

1. Follow [data preparation](data.md) and [service setup](environments.md). The Hub tables share a readable schema; they **do not replace** service-native manifests, task files, mirrors, images, the Shop catalog or private graders.
2. Use a clean source checkout. Give evaluation a fresh `state_root` and a separate output directory. Training and evaluation use the same service ports; do not run both deployments on the same ports.

   ```bash
   python -m camg.configure --split test --deployment deployment.local.json --output prepared/test
   # Example: start the Coding service in its own terminal
   python -m camg.serve --config prepared/test/coding.json
   ```

3. Use `prepared/test/routes.json` and `prepared/test/test_schedule.jsonl` with your evaluation harness. The configured schedule also includes the route hashes. Check each service's identity and reset behavior before running the full panel. Use the exported student alone with the teacher disabled, its exact tokenizer and chat template, and identical tool, context, output and action budgets across methods. Keep token-level tool dispatch, multi-call responses, reasoning removal and context resets. Record the General and Visual judge versions and rubrics. Checkpoint export utilities are in `verl/model_merger/`.

## Aggregate graded results

Supply one JSON object per task. Here is the format for the first Coding task (illustrative score):

```json
{"environment":"coding","task_id":"buriy__python-readability.40256f40.lm_rewrite__93d7eh3y","data_idx":364,"score":1}
```

```bash
python -m camg.evaluate --environment coding --results coding-results.jsonl --output outputs/coding
# For all 640 grades, omit --environment:
python -m camg.evaluate --results results.jsonl --output outputs/all
```

Use binary task success (0 or 1) for Shop, Coding, AutoResearch and General. For General this is the rubric’s accept/reject decision. For Visual use the absolute single-site judge score (0 to 1), with zero for an episode ending without a submission. Do not use a group-relative training rank. `data_idx` is optional but must match when given. The command rejects missing, duplicate, unknown or invalid grades. `metrics.json` reports the task count and mean percentage per environment and their equally weighted mean. Report infrastructure failures separately and retain the complete per-task records; never reduce the denominator silently or substitute training rewards for success.
