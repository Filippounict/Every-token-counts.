#!/usr/bin/env python3
"""Run local Ollama + CodeCarbon experiments for RQ1, RQ2a, RQ2b, and RQ3."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
from typing import Any, Dict, List, Set

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    COUNTRY_ISO,
    GSM8K_FILE,
    IDLE_BASELINE_SEC,
    MODEL_NAME,
    OLLAMA_BASE_URL,
    RESULTS_DIR,
    RQ1_ANSWER_CAPS,
    RQ1_PROMPT_TARGETS,
    RQ2A_TOKEN_CAPS,
    RQ2A_WORD_LIMIT_MAX_TOKENS,
    RQ2A_WORD_LIMITS,
    RQ2B_DISTRACTOR_TARGETS,
    RQ2B_MAX_TOKENS,
    RQ3_CONDITIONS,
    RUN_PRESETS,
    SEED,
    TEMPERATURE,
    TRIVIAQA_FILE,
)
from src.energy import EnergyMeter, collect_machine_metadata, measure_idle_baseline
from src.ollama_client import check_ollama_ready, query_ollama, warmup_model
from src.prompts import build_rq1_prompt, build_task_prompt
from src.scoring import score_response

CSV_COLUMNS = [
    "job_key",
    "timestamp_utc",
    "rq",
    "task",
    "item_id",
    "condition",
    "repeat",
    "model",
    "think",
    "num_predict",
    "word_limit",
    "target_prompt_tokens",
    "distractor_tokens",
    "prompt_tokens",
    "generated_tokens",
    "done_reason",
    "runtime_sec",
    "prompt_eval_sec",
    "eval_sec",
    "energy_mwh",
    "cpu_energy_mwh",
    "gpu_energy_mwh",
    "ram_energy_mwh",
    "avg_power_w",
    "emissions_gco2eq",
    "correct",
    "gold_answer",
    "extracted_prediction",
    "thinking_chars",
    "response_chars",
    "response_preview",
]


def load_jsonl(path: Path, limit: int) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    items: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
            if len(items) >= limit:
                break
    return items


def build_rq1_jobs(repeats: int, rng: random.Random) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    variant = 0
    for rep in range(1, repeats + 1):
        for p_target in RQ1_PROMPT_TARGETS:
            for a_cap in RQ1_ANSWER_CAPS:
                prompt = build_rq1_prompt(target_prompt_tokens=p_target, variant_index=variant)
                variant += 1
                jobs.append(
                    {
                        "job_key": f"rq1|p{p_target}_a{a_cap}|rep{rep}",
                        "rq": "RQ1",
                        "task": "controlled_sweep",
                        "item_id": f"rq1_p{p_target}_a{a_cap}",
                        "condition": f"p{p_target}_a{a_cap}",
                        "repeat": rep,
                        "think": False,
                        "num_predict": a_cap,
                        "word_limit": 0,
                        "target_prompt_tokens": p_target,
                        "distractor_tokens": 0,
                        "prompt": prompt,
                        "gold_answer": "",
                        "aliases": [],
                    }
                )
    rng.shuffle(jobs)
    return jobs


def build_rq2a_jobs(
    items: List[Dict[str, Any]], repeats: int, rng: random.Random
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for rep in range(1, repeats + 1):
        for item in items:
            for cap in RQ2A_TOKEN_CAPS:
                cond = f"cap_{cap}"
                jobs.append(
                    {
                        "job_key": f"rq2a|{item['item_id']}|{cond}|rep{rep}",
                        "rq": "RQ2a",
                        "task": item["task"],
                        "item_id": item["item_id"],
                        "condition": cond,
                        "repeat": rep,
                        "think": False,
                        "num_predict": cap,
                        "word_limit": 0,
                        "target_prompt_tokens": 0,
                        "distractor_tokens": 0,
                        "prompt": build_task_prompt(item["task"], item["question"]),
                        "gold_answer": item["gold_answer"],
                        "aliases": item.get("aliases", [item["gold_answer"]]),
                    }
                )
            for wlim in RQ2A_WORD_LIMITS:
                cond = f"words_{wlim}"
                jobs.append(
                    {
                        "job_key": f"rq2a|{item['item_id']}|{cond}|rep{rep}",
                        "rq": "RQ2a",
                        "task": item["task"],
                        "item_id": item["item_id"],
                        "condition": cond,
                        "repeat": rep,
                        "think": False,
                        "num_predict": RQ2A_WORD_LIMIT_MAX_TOKENS,
                        "word_limit": wlim,
                        "target_prompt_tokens": 0,
                        "distractor_tokens": 0,
                        "prompt": build_task_prompt(
                            item["task"], item["question"], word_limit=wlim
                        ),
                        "gold_answer": item["gold_answer"],
                        "aliases": item.get("aliases", [item["gold_answer"]]),
                    }
                )
    rng.shuffle(jobs)
    return jobs


def build_rq2b_jobs(
    items: List[Dict[str, Any]], repeats: int, rng: random.Random
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for rep in range(1, repeats + 1):
        for idx, item in enumerate(items):
            for dist_tok in RQ2B_DISTRACTOR_TARGETS:
                cond = f"distractor_{dist_tok}"
                jobs.append(
                    {
                        "job_key": f"rq2b|{item['item_id']}|{cond}|rep{rep}",
                        "rq": "RQ2b",
                        "task": item["task"],
                        "item_id": item["item_id"],
                        "condition": cond,
                        "repeat": rep,
                        "think": False,
                        "num_predict": RQ2B_MAX_TOKENS,
                        "word_limit": 0,
                        "target_prompt_tokens": 0,
                        "distractor_tokens": dist_tok,
                        "prompt": build_task_prompt(
                            item["task"],
                            item["question"],
                            distractor_tokens=dist_tok,
                            distractor_offset=idx + rep,
                        ),
                        "gold_answer": item["gold_answer"],
                        "aliases": item.get("aliases", [item["gold_answer"]]),
                    }
                )
    rng.shuffle(jobs)
    return jobs


def build_rq3_jobs(
    items: List[Dict[str, Any]], repeats: int, rng: random.Random
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for rep in range(1, repeats + 1):
        for item in items:
            for spec in RQ3_CONDITIONS:
                cond = spec["condition"]
                jobs.append(
                    {
                        "job_key": f"rq3|{item['item_id']}|{cond}|rep{rep}",
                        "rq": "RQ3",
                        "task": item["task"],
                        "item_id": item["item_id"],
                        "condition": cond,
                        "repeat": rep,
                        "think": spec["think"],
                        "num_predict": spec["num_predict"],
                        "word_limit": 0,
                        "target_prompt_tokens": 0,
                        "distractor_tokens": 0,
                        "prompt": build_task_prompt(item["task"], item["question"]),
                        "gold_answer": item["gold_answer"],
                        "aliases": item.get("aliases", [item["gold_answer"]]),
                    }
                )
    rng.shuffle(jobs)
    return jobs


def load_completed_keys(csv_path: Path) -> Set[str]:
    if not csv_path.exists():
        return set()
    completed: Set[str] = set()
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("job_key"):
                completed.add(row["job_key"])
    return completed


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local LLM energy and accuracy experiments.")
    parser.add_argument("--mode", choices=list(RUN_PRESETS.keys()), default="quick")
    parser.add_argument("--items", type=int, default=None)
    parser.add_argument("--repeats", type=int, default=None)
    parser.add_argument("--rq1-repeats", type=int, default=None)
    parser.add_argument(
        "--rqs",
        nargs="+",
        choices=["rq1", "rq2a", "rq2b", "rq3"],
        default=["rq1", "rq2a", "rq2b", "rq3"],
    )
    parser.add_argument("--model", type=str, default=MODEL_NAME)
    parser.add_argument("--country", type=str, default=COUNTRY_ISO)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    preset = RUN_PRESETS[args.mode]
    items_per_task = args.items if args.items is not None else preset["items_per_task"]
    repeats = args.repeats if args.repeats is not None else preset["repeats"]
    rq1_repeats = args.rq1_repeats if args.rq1_repeats is not None else preset["rq1_repeats"]
    out_dir = args.out_dir if args.out_dir is not None else RESULTS_DIR / f"{args.mode}_run"
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "experiment_results.csv"

    print(f"Starting run: mode={args.mode}, model={args.model}, out={out_dir}")
    check_ollama_ready(model=args.model, base_url=OLLAMA_BASE_URL)

    gsm_items = load_jsonl(GSM8K_FILE, limit=items_per_task)
    triv_items = load_jsonl(TRIVIAQA_FILE, limit=items_per_task)
    all_items = gsm_items + triv_items
    print(f"Loaded {len(gsm_items)} GSM8K and {len(triv_items)} TriviaQA items.")

    rng = random.Random(args.seed)
    jobs: List[Dict[str, Any]] = []
    if "rq1" in args.rqs:
        jobs.extend(build_rq1_jobs(repeats=rq1_repeats, rng=rng))
    if "rq2a" in args.rqs:
        jobs.extend(build_rq2a_jobs(items=all_items, repeats=repeats, rng=rng))
    if "rq2b" in args.rqs:
        jobs.extend(build_rq2b_jobs(items=all_items, repeats=repeats, rng=rng))
    if "rq3" in args.rqs:
        jobs.extend(build_rq3_jobs(items=all_items, repeats=repeats, rng=rng))
    rng.shuffle(jobs)

    completed_keys = load_completed_keys(csv_path) if args.resume else set()
    if not args.resume and csv_path.exists():
        csv_path.unlink()

    pending_jobs = [j for j in jobs if j["job_key"] not in completed_keys]
    print(f"Jobs total={len(jobs)}, completed={len(completed_keys)}, remaining={len(pending_jobs)}")

    started_utc = datetime.now(timezone.utc).isoformat()

    print(f"Measuring {IDLE_BASELINE_SEC}s idle baseline...")
    idle_reading = measure_idle_baseline(
        output_dir=out_dir, seconds=IDLE_BASELINE_SEC, country_iso=args.country
    )
    print(
        f"Idle baseline: {idle_reading.energy_mwh:.2f} mWh in {idle_reading.duration_sec:.2f}s "
        f"({idle_reading.avg_power_w:.1f} W)"
    )

    warmup_res = warmup_model(model=args.model, base_url=OLLAMA_BASE_URL)
    print(f"Warmup done in {warmup_res.runtime_sec:.2f}s.")

    write_header = not csv_path.exists()
    with csv_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if write_header:
            writer.writeheader()

        for idx, job in enumerate(pending_jobs, start=1):
            with EnergyMeter(
                project_name=job["job_key"],
                output_dir=out_dir,
                country_iso=args.country,
            ) as meter:
                res = query_ollama(
                    prompt=job["prompt"],
                    num_predict=job["num_predict"],
                    think=job["think"],
                    model=args.model,
                    temperature=TEMPERATURE,
                    seed=args.seed,
                    base_url=OLLAMA_BASE_URL,
                )

            assert meter.reading is not None
            if job["task"] in ("gsm8k", "triviaqa"):
                is_correct, pred_str = score_response(
                    task=job["task"],
                    response_text=res.response_text,
                    gold_answer=job["gold_answer"],
                    aliases=job["aliases"],
                )
            else:
                is_correct, pred_str = "", ""

            preview = res.response_text.replace("\n", " ").replace("\r", " ")[:140]
            row = {
                "job_key": job["job_key"],
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "rq": job["rq"],
                "task": job["task"],
                "item_id": job["item_id"],
                "condition": job["condition"],
                "repeat": job["repeat"],
                "model": args.model,
                "think": int(job["think"]),
                "num_predict": job["num_predict"],
                "word_limit": job["word_limit"],
                "target_prompt_tokens": job["target_prompt_tokens"],
                "distractor_tokens": job["distractor_tokens"],
                "prompt_tokens": res.prompt_tokens,
                "generated_tokens": res.generated_tokens,
                "done_reason": res.done_reason,
                "runtime_sec": round(res.runtime_sec, 4),
                "prompt_eval_sec": round(res.prompt_eval_sec, 4),
                "eval_sec": round(res.eval_sec, 4),
                "energy_mwh": round(meter.reading.energy_mwh, 4),
                "cpu_energy_mwh": round(meter.reading.cpu_energy_mwh, 4),
                "gpu_energy_mwh": round(meter.reading.gpu_energy_mwh, 4),
                "ram_energy_mwh": round(meter.reading.ram_energy_mwh, 4),
                "avg_power_w": round(meter.reading.avg_power_w, 2),
                "emissions_gco2eq": round(meter.reading.emissions_gco2eq, 6),
                "correct": is_correct,
                "gold_answer": job["gold_answer"],
                "extracted_prediction": pred_str,
                "thinking_chars": len(res.thinking_text),
                "response_chars": len(res.response_text),
                "response_preview": preview,
            }
            writer.writerow(row)
            f.flush()

            status = f"acc={is_correct}" if is_correct != "" else "sweep"
            print(
                f"{idx}/{len(pending_jobs)} {job['rq']} {job['task']} {job['condition']} "
                f"in={res.prompt_tokens} out={res.generated_tokens} "
                f"{res.runtime_sec:.2f}s {meter.reading.energy_mwh:.2f}mWh {status}",
                flush=True,
            )

    finished_utc = datetime.now(timezone.utc).isoformat()
    metadata = {
        "project": "Every Token Counts: Energy and Accuracy of a Small Local LLM (SusCo26)",
        "started_utc": started_utc,
        "finished_utc": finished_utc,
        "mode": args.mode,
        "rqs": args.rqs,
        "model": args.model,
        "temperature": TEMPERATURE,
        "seed": args.seed,
        "country_iso": args.country,
        "items_per_task": items_per_task,
        "repeats": repeats,
        "rq1_repeats": rq1_repeats,
        "total_jobs_planned": len(jobs),
        "idle_baseline": {
            "duration_sec": round(idle_reading.duration_sec, 3),
            "energy_mwh": round(idle_reading.energy_mwh, 4),
            "cpu_energy_mwh": round(idle_reading.cpu_energy_mwh, 4),
            "ram_energy_mwh": round(idle_reading.ram_energy_mwh, 4),
            "avg_power_w": round(idle_reading.avg_power_w, 2),
        },
        "machine": collect_machine_metadata(),
        "results_csv_sha256": sha256_file(csv_path) if csv_path.exists() else "",
    }
    meta_path = out_dir / "run_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Saved results to {csv_path}")
    print(f"Saved metadata to {meta_path}")


if __name__ == "__main__":
    main()
