# Coding Agent Memory Gym

Train language-model agents to use files as memory during long tasks.

**[CAMP — Accepted at ICLR 2027](https://openreview.net/forum?id=wc1mFO47j4)** · [BibTeX](#8-citation)

[CAMP paper](https://arxiv.org/abs/2609.34422) · [CAMP project](https://liruiluo.github.io/agentmemorygym/) · [CAMP-II paper](https://arxiv.org/abs/2611.14009) · [CAMP-II project](https://liruiluo.github.io/agentmemorygym-v2/) · [Dataset](https://huggingface.co/datasets/LiruiLuo/CAMG-II)

This repository brings together **one environment suite, CAMG-II**, and two training methods:

| Method | Learning signal | Teacher during training | Teacher during evaluation |
|---|---|---|---|
| **CAMP** (ICLR 2027) — reinforcement learning (RL) | Task rewards, with an actor and a learned value function | No | No |
| **CAMP-II** — on-policy distillation (OPD) | Token-level feedback from a frozen teacher on the student's own trajectories | Yes | No |

Both recipes use the **same CAMG-II tasks and environment interfaces**.

## 1. What the environments do

| Environment | Task | Feedback |
|---|---|---|
| **Shop** | Complete six related shopping sessions while remembering earlier requirements | Purchase correctness and task progress |
| **Coding** | Fix a software issue in a repository | Executable tests |
| **AutoResearch** | Build and improve a machine-learning solution | The task's native metric, checked separately from the agent |
| **General** | Complete knowledge-work tasks using tools | Task-specific verification and rubric-based judging |
| **Visual** | Implement a website from a user request | Screenshot-based visual assessment |

The agent works in an episode-specific directory. Its files survive context resets; the active model context does not. Memory is written and read through ordinary file operations, without a separate reward for writing notes. Environment-specific task actions are also preserved.

## 2. Install

The CUDA training environment requires **Linux x86-64, Python 3.12 and eight compatible NVIDIA GPUs**. Task services have additional dependencies; see [environment setup](docs/environments.md). Configuration inspection and lightweight tests also run on a Mac or CPU machine.

```bash
git clone https://github.com/jd-opensource/CodingAgentMemoryGym.git
cd CodingAgentMemoryGym
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest tests/unit
```

For training, install the [pinned training dependencies](docs/training.md#installation) in a separate environment and use the modified framework included in `verl/`.

## 3. Prepare data and task services

Download the [CAMG-II dataset](https://huggingface.co/datasets/LiruiLuo/CAMG-II), then follow [data preparation](docs/data.md) and [environment setup](docs/environments.md). The data package includes ordered task definitions, General task files, Coding source data, and ready-made AutoResearch archives. Shop catalog files are fetched directly from their original publisher.

The included `camg/data/train_schedule.jsonl` specifies **12,800 ordered task references**. Download the corresponding task assets with the data-preparation commands. The default recipes run for 100 updates with 64 completed episodes per update.

All task services bind to loopback by default. Run the services and their clients on the same host. Never expose these execution services directly to the Internet.

## 4. Train

First obtain local copies of [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) and, for OPD, [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B). Preserve the model, tokenizer and chat-template versions together.

**CAMP reinforcement learning:**

```bash
python -m camp.train --method rl \
  --student /models/Qwen3.5-4B \
  --routes ./prepared/routes.json \
  --schedule ./prepared/train_schedule.jsonl \
  --output ./runs/camp-rl
```

**CAMP-II on-policy distillation:**

```bash
python -m camp.train --method opd \
  --student /models/Qwen3.5-4B \
  --teacher /models/Qwen3.8-27B \
  --routes ./prepared/routes.json \
  --schedule ./prepared/train_schedule.jsonl \
  --output ./runs/camp-ii-opd
```

Append `--print-config` to inspect the resolved command, or `--check-inputs` to validate local input files. A new run requires an empty output directory. Resuming requires an explicit `--resume` checkpoint.

See [training](docs/training.md) for hardware allocation, algorithm settings, checkpoints and troubleshooting.

## 5. Evaluate

[CAMG-II on Hugging Face](https://huggingface.co/datasets/LiruiLuo/CAMG-II) provides a fixed `test` split for **Coding, Shop, AutoResearch, General and Visual** (128 tasks each, 640 total).

```python
from datasets import load_dataset  # pip install datasets

coding = load_dataset("LiruiLuo/CAMG-II", "coding", split="test")
```

Run `python -m camg.evaluate --output outputs/eval` to export all 640 ordered task IDs and service indices offline. For a single panel add `--environment coding`. Use `python -m camg.download --test-only --output downloads/test` with the `data` extra for the pinned Parquet files.

Evaluate the trained student without a teacher, using the same task split, tool interface, context budget and judge configuration for both methods. See the [evaluation protocol](docs/evaluation.md).

## 6. Repository guide

```text
camp/                     RL and OPD training code
  rl/                     Task-reward RL integration
  opd/                    On-policy distillation integration
  configs/                Separate method recipes
camg/                     Shared clients, task services and data preparation
  services/               Shop, Coding, AutoResearch, General and Visual
  data/                   Ordered task references and dataset manifests
runtimes/autoresearch/    Isolated execution and private grading runtime
third_party/mimo_runtime/ Required General/Visual runtime components
verl/                    Distributed training framework snapshot
scripts/                  Installation and verification helpers
tests/                    Local and training-runtime tests
docs/                     Setup, methods, data, evaluation and testing
```

The interface keys `webshop`, `swesmith`, `openmle_fast`, `agentgeneral` and `webdev` correspond to Shop, Coding, AutoResearch, General and Visual, respectively. See [testing](docs/verification.md) for development commands.

## 7. Licenses and attribution

Repository code is distributed under [Apache-2.0](LICENSE), with retained MIT and Apache notices for incorporated components. See [third-party notices](THIRD_PARTY.md). In particular, OpenMLE materials and their underlying datasets can carry noncommercial or other source-specific terms. The repository license does not replace those terms.

Source and packaging changes are recorded in [provenance](docs/provenance.md).

## 8. Citation

If you use this repository, please cite the relevant work along with the original task sources listed in [third-party notices](THIRD_PARTY.md).

**CAMP (ICLR 2027):**

```bibtex
@inproceedings{luo2027coding,
  title={Coding Agent Memory Post-training: Unlocking the Memory Potential of Pre-trained File Operations for Long-Horizon Tasks via Reinforcement Learning},
  author={Luo, Lirui and Mao, Kelong and Xia, Heming and Li, Rongqing and
          Yang, Xinwei and Chen, Luyu and Wong, Kieran and Guo, Yudong and
          Wang, Xinrui and Zhu, Jiayin and Gu, Simiu and Xu, Sulong and Fang, Cong},
  booktitle={The Fifteenth International Conference on Learning Representations},
  year={2027},
  url={https://openreview.net/forum?id=wc1mFO47j4}
}
```

**CAMP-II (arXiv:2611.14009):**

```bibtex
@article{luo2026campii,
  title={Coding Agent Memory Post-Training II: Unlocking the Memory Potential of Pre-trained File Operations for Long-Horizon Tasks via On-Policy Distillation},
  author={Luo, Lirui and Mao, Kelong and Yang, Xinwei and Li, Rongqing and
          Chen, Luyu and Wong, Kieran and Guo, Yudong and Wang, Xinrui and
          Zhu, Jiayin and Yao, Pu and Gu, Simiu and Xu, Sulong and Fang, Cong},
  year={2026},
  eprint={2611.14009},
  archivePrefix={arXiv},
  url={https://arxiv.org/abs/2611.14009}
}
```
