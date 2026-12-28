#!/usr/bin/env python3
"""Download 100 GSM8K test items and 100 TriviaQA validation items from Hugging Face."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR, GSM8K_FILE, TRIVIAQA_FILE

HF_ROWS_URL = "https://datasets-server.huggingface.co/rows"


def fetch_hf_rows(
    dataset: str,
    config: str,
    split: str,
    count: int = 100,
    verify_ssl: bool = True,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    offset = 0
    while len(rows) < count:
        batch_size = min(100, count - len(rows))
        params = {
            "dataset": dataset,
            "config": config,
            "split": split,
            "offset": offset,
            "length": batch_size,
        }
        resp = requests.get(HF_ROWS_URL, params=params, timeout=30, verify=verify_ssl)
        resp.raise_for_status()
        payload = resp.json()
        page_rows = [entry["row"] for entry in payload.get("rows", [])]
        if not page_rows:
            break
        rows.extend(page_rows)
        offset += len(page_rows)
    return rows[:count]


def parse_gsm8k_gold(answer_field: str) -> str:
    if "####" in answer_field:
        return answer_field.split("####")[-1].strip().replace(",", "")
    return answer_field.strip().replace(",", "")


def prepare_gsm8k(count: int, out_path: Path, verify_ssl: bool = True) -> int:
    raw_rows = fetch_hf_rows(
        dataset="openai/gsm8k",
        config="main",
        split="test",
        count=count,
        verify_ssl=verify_ssl,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for idx, row in enumerate(raw_rows, start=1):
            gold = parse_gsm8k_gold(row["answer"])
            record = {
                "item_id": f"gsm8k_{idx:03d}",
                "task": "gsm8k",
                "question": row["question"].strip(),
                "gold_answer": gold,
                "aliases": [gold],
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return len(raw_rows)


def prepare_triviaqa(count: int, out_path: Path, verify_ssl: bool = True) -> int:
    raw_rows = fetch_hf_rows(
        dataset="mandarjoshi/trivia_qa",
        config="rc.nocontext",
        split="validation",
        count=count,
        verify_ssl=verify_ssl,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for idx, row in enumerate(raw_rows, start=1):
            ans_obj = row.get("answer", {}) or {}
            canonical = str(ans_obj.get("value", "")).strip()
            aliases_raw = [canonical]
            aliases_raw.extend(ans_obj.get("aliases", []) or [])
            aliases_raw.extend(ans_obj.get("normalized_aliases", []) or [])
            seen = set()
            aliases: List[str] = []
            for a in aliases_raw:
                s = str(a).strip()
                if s and s.lower() not in seen:
                    seen.add(s.lower())
                    aliases.append(s)

            record = {
                "item_id": f"triviaqa_{idx:03d}",
                "task": "triviaqa",
                "question": row["question"].strip(),
                "gold_answer": canonical,
                "aliases": aliases,
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return len(raw_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download GSM8K and TriviaQA subsets.")
    parser.add_argument("--count", type=int, default=100, help="Items per dataset.")
    parser.add_argument("--insecure", action="store_true", help="Skip TLS verification.")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    verify_ssl = not args.insecure

    n_gsm = prepare_gsm8k(args.count, GSM8K_FILE, verify_ssl=verify_ssl)
    print(f"Saved {n_gsm} GSM8K items to {GSM8K_FILE}")

    n_triv = prepare_triviaqa(args.count, TRIVIAQA_FILE, verify_ssl=verify_ssl)
    print(f"Saved {n_triv} TriviaQA items to {TRIVIAQA_FILE}")


if __name__ == "__main__":
    main()
