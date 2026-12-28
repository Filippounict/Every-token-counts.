# Every Token Counts: Energy and Accuracy of a Small Local LLM

SusCo26 - Sustainable Computing, ENHANCE Edition Winter 2026/27  
Authors: Mateusz Fydrych, Filippo Bascetta, Hazem Salama  
Universities: TU Berlin, Politecnico di Milano, Universitat Politecnica de Valencia, Gdansk University of Technology

## Overview

This repository contains the code, datasets, raw measurements, and analysis scripts for our SusCo26 project evaluating energy consumption, runtime, and accuracy trade-offs of a small local LLM (`qwen3:1.7b` in Ollama) on a consumer laptop CPU (Lenovo, Intel Core i5-13420H, 16 GB RAM).

Energy is estimated with CodeCarbon 3.3.2 (`tracking_mode="machine"`, 1 s sampling, `country_iso_code="DEU"`) after a 5 s idle baseline and a warm-up call. Because Windows does not expose a hardware CPU energy counter (RAPL), CodeCarbon models CPU power from load and uses a fixed RAM estimate (~10 W); runtime and the CPU/RAM split are logged alongside estimated mWh.

## Research Questions

All runs use `qwen3:1.7b` in Ollama (`temperature=0`, `seed=42`, randomized execution order).

| RQ | Question | Conditions |
| :--- | :--- | :--- |
| RQ1 | Does an answer token cost more energy than a prompt token? | Prompt ~64, ~256, ~1024 x Answer 32, 128, 256 tokens (thinking off) |
| RQ2a | How do token caps and word limits change accuracy and energy? | Hard caps 32, 64, 128, 256 tokens; prompt limits "answer in 15 / 60 words" (cap 256) |
| RQ2b | Does unrelated text around the same question change accuracy and energy? | 0, ~260, or ~920 tokens of unrelated notes around the question (cap 256) |
| RQ3 | How much energy does thinking mode add, and how much accuracy does it buy? | Thinking off vs. on; budget 256 vs. 2048 tokens |

## Repository Layout

```text
.
├── data/
│   ├── distractor_notes.txt        # Unrelated neutral notes for RQ1 and RQ2b
│   ├── gsm8k_100.jsonl             # 100 GSM8K test items
│   └── triviaqa_100.jsonl          # 100 TriviaQA validation items with aliases
├── src/
│   ├── config.py                   # Experiment parameters and presets
│   ├── ollama_client.py            # HTTP client for Ollama /api/chat
│   ├── energy.py                   # CodeCarbon 3.3.2 wrapper and idle baseline
│   ├── prompts.py                  # Prompt builders for RQ1-RQ3
│   └── scoring.py                  # GSM8K final-number and TriviaQA alias scoring
├── scripts/
│   ├── prepare_datasets.py         # Downloads GSM8K and TriviaQA subsets
│   ├── run_experiments.py          # Runs experiments with incremental CSV logging and --resume
│   └── analyze_results.py          # Generates summary CSV/JSON tables and PNG figures
├── tests/
│   └── test_scoring_and_prompts.py # Unit tests
├── results/
│   └── final_run/                  # 2,627-query measurements, metadata, and summary tables
├── figures/                        # Generated plots for RQ1-RQ3
└── requirements.txt
```

## Setup and Usage

1. Install Ollama and pull the model:
```bash
ollama pull qwen3:1.7b
ollama serve
```

2. Create a Python 3.10+ virtual environment and install dependencies:
```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. Run unit tests:
```bash
python -m unittest discover -s tests -v
```

4. Run experiments (plug into AC power and close background apps):
```bash
# Quick check (5 items/task, 1 repeat)
python scripts/run_experiments.py --mode quick --out-dir results/quick_run

# Full 100-item run (1 repeat on RQ2a/RQ2b/RQ3, 3 repeats on RQ1)
python scripts/run_experiments.py --mode full --items 100 --repeats 1 --rq1-repeats 3 --out-dir results/final_run --resume
```

5. Generate summary tables and figures:
```bash
python scripts/analyze_results.py --csv results/final_run/experiment_results.csv --out-dir figures
```

## Main Results (`results/final_run`, 2,627 queries)

Collected on Intel Core i5-13420H (16 GB RAM), `qwen3:1.7b`, CodeCarbon 3.3.2 (`DEU`), total runtime 8 h 31 m, total estimated energy 172.7 Wh (idle baseline 11.8 W; active mean 22.6 W; 57.8% CPU, 42.2% RAM).

- **RQ1:** Prompt slope = 0.082 mWh/token, answer slope = 0.335 mWh/token (4.09x higher energy per generated token). Randomized ordering removes the KV-cache artifact seen in the pilot, giving a strictly monotonic 3x3 heatmap (24.2 to 188.2 mWh).
- **RQ2a:** Prompt word limits outperform hard token caps. On GSM8K, `"Answer in 15 words"` reaches 51% accuracy at 34.1 mWh (66.9 mWh/correct), whereas `cap_64` uses 33.3 mWh for 4% accuracy (99% truncated). `"Answer in 60 words"` reaches 57% at 42.9 mWh (75.2 mWh/correct), compared to `cap_256` at 65% and 64.9 mWh (99.9 mWh/correct). On TriviaQA, `"Answer in 15 words"` matches cap accuracy (15% vs. 16%) while cutting mWh/correct by 24% (84.4 vs. 110.8).
- **RQ2b:** Adding ~920 tokens of unrelated notes around the question leaves accuracy nearly unchanged (58% to 60% on GSM8K; 15% to 15% on TriviaQA) while increasing energy per correct answer by 78% on GSM8K (111.8 to 199.3 mWh) and 3.4x on TriviaQA (120.9 to 414.5 mWh).
- **RQ3:** At a 256-token budget, enabling thinking drops GSM8K accuracy from 64% to 1% (100% hit the cap mid-reasoning) while increasing energy (66.1 to 97.1 mWh). At a 2048-token budget, thinking adds +6 pp on GSM8K (66% to 72%) at 6.5x energy per query (68.5 to 446.3 mWh; 619.9 mWh/correct; 69.1 s) and +4 pp on TriviaQA (16% to 20%) at 9.7x energy (17.9 to 174.0 mWh).

## References

1. UNESCO & UCL (2025). *Smarter, Smaller, Stronger.*
2. Fernandez et al. (2025). *Energy Considerations of LLM Inference.* ACL.
3. Levy et al. (2024). *Same Task, More Tokens.* ACL.
4. Liu et al. (2024). *Lost in the Middle.* TACL 12.
5. Samsi et al. (2023). *From Words to Watts.* HPEC.
6. Cobbe et al. (2021). *Training Verifiers to Solve Math Word Problems (GSM8K).*
7. Joshi et al. (2017). *TriviaQA.* ACL.
