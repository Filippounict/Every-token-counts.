#!/usr/bin/env python3
"""Compute medians, IQRs, OLS regression stats, and paired Wilcoxon / McNemar tests."""

import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def exact_binomial_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial p-value for p=0.5 (used by McNemar exact test)."""
    if n == 0:
        return 1.0
    m = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(m + 1)) / (2**n)
    return min(1.0, 2.0 * tail)


def mcnemar_test(a: np.ndarray, b: np.ndarray):
    """Paired McNemar exact test on binary outcomes a and b."""
    b01 = int(np.sum((a == 0) & (b == 1)))
    b10 = int(np.sum((a == 1) & (b == 0)))
    n_disc = b01 + b10
    p_val = exact_binomial_two_sided(b01, n_disc)
    return {"b01": b01, "b10": b10, "n_discordant": n_disc, "p_value": p_val}


def wilcoxon_signed_rank(x: np.ndarray, y: np.ndarray):
    """Normal-approximation two-sided Wilcoxon signed-rank test (with tie correction)."""
    diff = x - y
    nz = diff[diff != 0]
    n = len(nz)
    if n == 0:
        return {"n_nonzero": 0, "z": 0.0, "p_value": 1.0, "median_diff": 0.0}
    abs_nz = np.abs(nz)
    order = np.argsort(abs_nz)
    ranks = np.empty(n, dtype=float)
    sorted_vals = abs_nz[order]
    i = 0
    tie_corr = 0.0
    while i < n:
        j = i + 1
        while j < n and sorted_vals[j] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        ranks[order[i:j]] = avg_rank
        t = j - i
        if t > 1:
            tie_corr += t * (t * t - 1)
        i = j

    w_plus = float(np.sum(ranks[nz > 0]))
    mean_w = n * (n + 1) / 4.0
    var_w = (n * (n + 1) * (2 * n + 1) - 0.5 * tie_corr) / 24.0
    if var_w <= 0:
        return {"n_nonzero": n, "z": 0.0, "p_value": 1.0, "median_diff": float(np.median(diff))}
    z = (w_plus - mean_w) / math.sqrt(var_w)
    p_val = math.erfc(abs(z) / math.sqrt(2.0))
    return {
        "n_nonzero": n,
        "w_plus": round(w_plus, 1),
        "z": round(z, 3),
        "p_value": p_val,
        "median_diff": round(float(np.median(diff)), 3),
    }


def ols_stats(x: np.ndarray, y: np.ndarray):
    """Simple linear regression slope, intercept, R^2, and slope SE."""
    n = len(x)
    x_mean = np.mean(x)
    y_mean = np.mean(y)
    sxx = float(np.sum((x - x_mean) ** 2))
    sxy = float(np.sum((x - x_mean) * (y - y_mean)))
    slope = sxy / sxx
    intercept = float(y_mean - slope * x_mean)
    y_hat = slope * x + intercept
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - y_mean) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    se_slope = math.sqrt((ss_res / max(1, n - 2)) / sxx) if n > 2 else 0.0
    return {
        "n": n,
        "slope": round(slope, 5),
        "se_slope": round(se_slope, 5),
        "intercept": round(intercept, 3),
        "r2": round(r2, 5),
    }


def distribution_rows(df: pd.DataFrame, rq: str, conditions):
    sub = df[df["rq"] == rq].copy()
    sub["correct_num"] = pd.to_numeric(sub["correct"], errors="coerce")
    out = []
    for task in ["gsm8k", "triviaqa"]:
        t_df = sub[sub["task"] == task]
        for cond in conditions:
            g = t_df[t_df["condition"] == cond]
            if g.empty:
                continue
            n = len(g)
            n_ok = int(g["correct_num"].sum())
            e = g["energy_mwh"].values
            rt = g["runtime_sec"].values
            tok = g["generated_tokens"].values
            out.append(
                {
                    "task": task,
                    "condition": cond,
                    "n": n,
                    "n_correct": n_ok,
                    "acc_pct": round(100.0 * n_ok / n, 1),
                    "energy_mean": round(float(np.mean(e)), 2),
                    "energy_sd": round(float(np.std(e, ddof=1)), 2),
                    "energy_median": round(float(np.median(e)), 2),
                    "energy_iqr": round(float(np.percentile(e, 75) - np.percentile(e, 25)), 2),
                    "energy_q25": round(float(np.percentile(e, 25)), 2),
                    "energy_q75": round(float(np.percentile(e, 75)), 2),
                    "runtime_mean": round(float(np.mean(rt)), 2),
                    "runtime_median": round(float(np.median(rt)), 2),
                    "runtime_iqr": round(float(np.percentile(rt, 75) - np.percentile(rt, 25)), 2),
                    "tokens_mean": round(float(np.mean(tok)), 1),
                    "tokens_median": round(float(np.median(tok)), 1),
                    "mwh_per_correct": round(float(np.sum(e) / n_ok), 2) if n_ok > 0 else None,
                    "hit_cap_pct": round(float((g["done_reason"] == "length").mean() * 100.0), 1),
                }
            )
    return out


def paired_compare(df: pd.DataFrame, rq: str, task: str, cond_a: str, cond_b: str):
    sub = df[(df["rq"] == rq) & (df["task"] == task)].copy()
    sub["correct_num"] = pd.to_numeric(sub["correct"], errors="coerce")
    a = sub[sub["condition"] == cond_a].set_index("item_id")
    b = sub[sub["condition"] == cond_b].set_index("item_id")
    common = a.index.intersection(b.index)
    a = a.loc[common]
    b = b.loc[common]
    return {
        "pair": f"{rq} {task}: {cond_a} vs {cond_b}",
        "n": len(common),
        "mcnemar_acc": mcnemar_test(a["correct_num"].values, b["correct_num"].values),
        "wilcoxon_energy": wilcoxon_signed_rank(a["energy_mwh"].values, b["energy_mwh"].values),
        "wilcoxon_runtime": wilcoxon_signed_rank(a["runtime_sec"].values, b["runtime_sec"].values),
    }


def main() -> None:
    csv_path = PROJECT_ROOT / "results" / "final_run" / "experiment_results.csv"
    df = pd.read_csv(csv_path)

    rq1 = df[df["rq"] == "RQ1"]
    rq1_prompt_raw = rq1[rq1["num_predict"] == 32]
    rq1_answer_raw = rq1[rq1["target_prompt_tokens"] == 64]

    rq1_cells = (
        rq1.groupby(["target_prompt_tokens", "num_predict"], as_index=False)
        .agg(
            n=("energy_mwh", "count"),
            prompt_tok_mean=("prompt_tokens", "mean"),
            gen_tok_mean=("generated_tokens", "mean"),
            energy_mean=("energy_mwh", "mean"),
            energy_sd=("energy_mwh", "std"),
            runtime_mean=("runtime_sec", "mean"),
            runtime_sd=("runtime_sec", "std"),
        )
        .round(2)
        .to_dict(orient="records")
    )

    stats = {
        "rq1_prompt_ols_raw": ols_stats(
            rq1_prompt_raw["prompt_tokens"].values, rq1_prompt_raw["energy_mwh"].values
        ),
        "rq1_answer_ols_raw": ols_stats(
            rq1_answer_raw["generated_tokens"].values, rq1_answer_raw["energy_mwh"].values
        ),
        "rq1_cells": rq1_cells,
        "rq2a_dist": distribution_rows(
            df, "RQ2a", ["cap_32", "cap_64", "cap_128", "cap_256", "words_15", "words_60"]
        ),
        "rq2b_dist": distribution_rows(
            df, "RQ2b", ["distractor_0", "distractor_260", "distractor_920"]
        ),
        "rq3_dist": distribution_rows(
            df, "RQ3", ["think_off_256", "think_off_2048", "think_on_256", "think_on_2048"]
        ),
        "paired_tests": [
            paired_compare(df, "RQ2a", "gsm8k", "cap_64", "words_15"),
            paired_compare(df, "RQ2a", "gsm8k", "cap_128", "words_60"),
            paired_compare(df, "RQ2a", "gsm8k", "cap_256", "words_60"),
            paired_compare(df, "RQ2a", "gsm8k", "cap_256", "words_15"),
            paired_compare(df, "RQ2a", "triviaqa", "cap_256", "words_15"),
            paired_compare(df, "RQ2b", "gsm8k", "distractor_0", "distractor_260"),
            paired_compare(df, "RQ2b", "gsm8k", "distractor_0", "distractor_920"),
            paired_compare(df, "RQ2b", "triviaqa", "distractor_0", "distractor_920"),
            paired_compare(df, "RQ3", "gsm8k", "think_off_256", "think_on_256"),
            paired_compare(df, "RQ3", "gsm8k", "think_off_2048", "think_on_2048"),
            paired_compare(df, "RQ3", "triviaqa", "think_off_2048", "think_on_2048"),
        ],
    }

    out_path = PROJECT_ROOT / "results" / "final_run" / "statistical_tests.json"
    out_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(f"Saved statistical tests to {out_path}")


if __name__ == "__main__":
    main()
