# Testing

## Local tests

Install the test dependencies in Python 3.12:

```bash
python -m pip install -e '.[test]'
python -m pytest tests/unit
```

To check the published test panels against the packaged task lists without running a model:

```bash
python -m pip install -e '.[data]'
python -m camg.download --test-only --output downloads/test
python -m camg.evaluate --dataset downloads/test --output outputs/verified
```

The expected result is 640 ordered tasks. To rebuild the five Parquet test tables, run `python scripts/build_test_tables.py --source /path/to/verified/CAMG-II --output outputs/tables` after a full verified download. Compare task contents rather than encoded bytes across PyArrow versions. The builder reads the AutoResearch source table from `metadata/autoresearch/heldout.parquet`. For verified v1.0 and v1.1 snapshots it uses the previous location.

Check the public AutoResearch split names and counts with `datasets` installed:

```python
from datasets import load_dataset

data = load_dataset("LiruiLuo/CAMG-II", "autoresearch")
assert {name: len(rows) for name, rows in data.items()} == {"train": 762, "test": 128}
```

The unit suite covers action protocols, training configuration, checkpoint restart, task manifests, archive extraction, runtime inventories and service cleanup.

Check source syntax, internal imports and documentation links:

```bash
python scripts/check_release.py
```

## Training tests

After installing the [Linux/CUDA training dependencies](training.md#installation), run:

```bash
CAMP_TEST_TRAINING=1 python -m pytest tests/training
```

The environment variable enables tests that require the training stack. Default test collection runs the lightweight suite.

## Build packages

```bash
python -m pip install build
python -m build
```

The build produces a wheel and source archive under `dist/`. The wheel contains training/client modules and task manifests. Use the full source checkout for service deployment, including `runtimes/` and `third_party/`.
