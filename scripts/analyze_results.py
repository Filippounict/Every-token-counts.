#!/usr/bin/env python3
"""Aggregate experiment_results.csv and plot figures for RQ1, RQ2a, RQ2b, and RQ3."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import REGION_CARBON_G_PER_KWH

NAVY = "#1B365D"
TEAL = "#0F766E"
AMBER = "#B45309"
CRIMSON = "#B91C1C"
SLATE = "#64748B"


def setup_plot_style() -> None:
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "grid.alpha": 0.28,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def linear_slope_intercept(x: np.ndarray, y: np.ndarray):
    if len(x) < 2 or np.allclose(x, x[0]):
        return 0.0, float(np.mean(y)) if len(y) else 0.0
    slope, intercept = np.polyfit(x, y, 1)
    return float(slope), float(intercept)


def summarize_by_task_and_condition(
    df: pd.DataFrame, condition_order: List[str]
) -> pd.DataFrame:
    work = df.copy()
    work["correct_num"] = pd.to_numeric(work["correct"], errors="coerce")

    rows = []
    for task in ["gsm8k", "triviaqa"]:
        sub_task = work[work["task"] == task]
        if sub_task.empty:
            continue
        for cond in condition_order:
            g = sub_task[sub_task["condition"] == cond]
            if g.empty:
                continue
            n = len(g)
            n_correct = int(g["correct_num"].sum())
            acc_pct = (n_correct / n) * 100.0 if n > 0 else 0.0
            total_mwh = float(g["energy_mwh"].sum())
            mean_mwh = float(g["energy_mwh"].mean())
            std_mwh = float(g["energy_mwh"].std(ddof=1)) if n > 1 else 0.0
            mwh_per_correct = (total_mwh / n_correct) if n_correct > 0 else float("nan")
            hit_cap_pct = float((g["done_reason"] == "length").mean() * 100.0)
            rows.append(
                {
                    "task": task,
                    "condition": cond,
                    "n_runs": n,
                    "n_correct": n_correct,
                    "accuracy_pct": round(acc_pct, 1),
                    "mean_prompt_tokens": round(float(g["prompt_tokens"].mean()), 1),
                    "mean_generated_tokens": round(float(g["generated_tokens"].mean()), 1),
                    "mean_runtime_sec": round(float(g["runtime_sec"].mean()), 2),
                    "mean_energy_mwh": round(mean_mwh, 2),
                    "std_energy_mwh": round(std_mwh, 2),
                    "mwh_per_correct": None
                    if pd.isna(mwh_per_correct)
                    else round(float(mwh_per_correct), 2),
                    "hit_cap_pct": round(hit_cap_pct, 1),
                    "mean_thinking_chars": round(float(g["thinking_chars"].mean()), 1),
                }
            )
    return pd.DataFrame(rows)


def analyze_rq1(df: pd.DataFrame, out_dir: Path, tables_dir: Path) -> Dict[str, Any]:
    rq1 = df[df["rq"] == "RQ1"].copy()
    if rq1.empty:
        return {}

    agg = (
        rq1.groupby(["target_prompt_tokens", "num_predict"], as_index=False)
        .agg(
            n_runs=("energy_mwh", "count"),
            mean_prompt_tokens=("prompt_tokens", "mean"),
            mean_generated_tokens=("generated_tokens", "mean"),
            mean_runtime_sec=("runtime_sec", "mean"),
            mean_energy_mwh=("energy_mwh", "mean"),
            std_energy_mwh=("energy_mwh", "std"),
        )
        .sort_values(["target_prompt_tokens", "num_predict"])
    )
    agg.to_csv(tables_dir / "summary_rq1.csv", index=False)

    min_cap = int(agg["num_predict"].min())
    min_prompt = int(agg["target_prompt_tokens"].min())

    prompt_sweep = agg[agg["num_predict"] == min_cap].sort_values("mean_prompt_tokens")
    answer_sweep = agg[agg["target_prompt_tokens"] == min_prompt].sort_values(
        "mean_generated_tokens"
    )

    p_slope, p_int = linear_slope_intercept(
        prompt_sweep["mean_prompt_tokens"].values, prompt_sweep["mean_energy_mwh"].values
    )
    a_slope, a_int = linear_slope_intercept(
        answer_sweep["mean_generated_tokens"].values, answer_sweep["mean_energy_mwh"].values
    )
    ratio = (a_slope / p_slope) if p_slope > 1e-9 else float("nan")

    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=300)
    px = prompt_sweep["mean_prompt_tokens"].values
    py = prompt_sweep["mean_energy_mwh"].values
    ax.scatter(px, py, color=SLATE, s=48, zorder=4)
    if len(px) >= 2:
        x_line = np.linspace(0, max(px) * 1.05, 50)
        ax.plot(
            x_line,
            p_slope * x_line + p_int,
            linestyle="--",
            color=SLATE,
            label=f"Prompt tokens ({p_slope:.3f} mWh/token)",
        )

    ax_x = answer_sweep["mean_generated_tokens"].values
    ax_y = answer_sweep["mean_energy_mwh"].values
    ax.scatter(ax_x, ax_y, color=NAVY, marker="s", s=52, zorder=4)
    if len(ax_x) >= 2:
        x_line_a = np.linspace(0, max(ax_x) * 1.15, 50)
        ax.plot(
            x_line_a,
            a_slope * x_line_a + a_int,
            linestyle="--",
            color=NAVY,
            label=f"Answer tokens ({a_slope:.3f} mWh/token)",
        )

    ax.set_xlabel("Tokens per query")
    ax.set_ylabel("Estimated energy per query (mWh)")
    title_ratio = f"{ratio:.2f}x" if not np.isnan(ratio) else "N/A"
    ax.set_title(f"RQ1: Answer vs. Prompt Token Energy (slope ratio = {title_ratio})")
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    ax.grid(True)
    ax.legend(frameon=True, facecolor="white")
    fig.tight_layout()
    fig.savefig(out_dir / "fig1_rq1_token_slopes.png")
    plt.close(fig)

    piv = agg.pivot(
        index="num_predict", columns="target_prompt_tokens", values="mean_energy_mwh"
    ).sort_index(ascending=False)
    fig, ax = plt.subplots(figsize=(6.0, 4.2), dpi=300)
    im = ax.imshow(piv.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(piv.columns)))
    ax.set_xticklabels([f"~{int(c)}" for c in piv.columns])
    ax.set_yticks(range(len(piv.index)))
    ax.set_yticklabels([str(int(r)) for r in piv.index])
    vmax = float(np.nanmax(piv.values)) if piv.size else 1.0
    for r_i in range(piv.shape[0]):
        for c_i in range(piv.shape[1]):
            val = piv.values[r_i, c_i]
            if not np.isnan(val):
                txt_color = "white" if val > 0.55 * vmax else "#111827"
                ax.text(
                    c_i,
                    r_i,
                    f"{val:.1f}",
                    ha="center",
                    va="center",
                    color=txt_color,
                    fontweight="bold",
                )
    ax.set_xlabel("Prompt length target (tokens)")
    ax.set_ylabel("Answer length cap (tokens)")
    ax.set_title("RQ1: Mean Estimated Energy per Query (mWh)")
    fig.colorbar(im, ax=ax, label="mWh / query")
    fig.tight_layout()
    fig.savefig(out_dir / "fig2_rq1_energy_heatmap.png")
    plt.close(fig)

    print(f"RQ1 prompt={p_slope:.4f} mWh/tok, answer={a_slope:.4f} mWh/tok, ratio={title_ratio}")
    return {
        "prompt_mwh_per_token": round(p_slope, 4),
        "answer_mwh_per_token": round(a_slope, 4),
        "answer_to_prompt_ratio": round(ratio, 2) if not np.isnan(ratio) else None,
    }


def analyze_rq2a(df: pd.DataFrame, out_dir: Path, tables_dir: Path) -> List[Dict[str, Any]]:
    rq2a = df[df["rq"] == "RQ2a"]
    if rq2a.empty:
        return []
    order = ["cap_32", "cap_64", "cap_128", "cap_256", "words_15", "words_60"]
    summary = summarize_by_task_and_condition(rq2a, order)
    summary.to_csv(tables_dir / "summary_rq2a.csv", index=False)

    tasks = [t for t in ["gsm8k", "triviaqa"] if t in summary["task"].unique()]
    fig, axes = plt.subplots(1, len(tasks), figsize=(6.2 * len(tasks), 4.2), dpi=300, sharey=True)
    if len(tasks) == 1:
        axes = [axes]

    label_map = {
        "cap_32": "Cap 32",
        "cap_64": "Cap 64",
        "cap_128": "Cap 128",
        "cap_256": "Cap 256",
        "words_15": "15 words",
        "words_60": "60 words",
    }

    for ax, task in zip(axes, tasks):
        sub = summary[summary["task"] == task]
        caps = sub[sub["condition"].str.startswith("cap_")]
        words = sub[sub["condition"].str.startswith("words_")]

        ax.plot(
            caps["mean_energy_mwh"],
            caps["accuracy_pct"],
            "o-",
            color=NAVY,
            linewidth=2,
            label="Hard token caps",
        )
        for _, row in caps.iterrows():
            cond = row["condition"]
            if task == "triviaqa" and cond == "cap_64":
                offset = (-12, -14)
            elif task == "triviaqa" and cond == "cap_256":
                offset = (-12, 10)
            elif task == "triviaqa" and cond == "cap_128":
                offset = (5, 7)
            else:
                offset = (5, 6)
            ax.annotate(
                label_map[cond],
                (row["mean_energy_mwh"], row["accuracy_pct"]),
                textcoords="offset points",
                xytext=offset,
                fontsize=8.5,
                color=NAVY,
            )

        if not words.empty:
            ax.scatter(
                words["mean_energy_mwh"],
                words["accuracy_pct"],
                marker="D",
                s=64,
                color=TEAL,
                zorder=5,
                label="Prompt word limits",
            )
            for _, row in words.iterrows():
                ax.annotate(
                    label_map[row["condition"]],
                    (row["mean_energy_mwh"], row["accuracy_pct"]),
                    textcoords="offset points",
                    xytext=(6, -12),
                    fontsize=8.5,
                    color=TEAL,
                    fontweight="bold",
                )

        ax.set_title(f"RQ2a ({task.upper()}): Output Limits")
        ax.set_xlabel("Mean estimated energy per query (mWh)")
        ax.set_ylim(-5, 108)
        ax.grid(True)
        ax.legend(loc="upper left", frameon=True, facecolor="white")

    axes[0].set_ylabel("Accuracy (%)")
    fig.tight_layout()
    fig.savefig(out_dir / "fig3_rq2a_output_limits.png")
    plt.close(fig)

    return summary.to_dict(orient="records")


def analyze_rq2b(df: pd.DataFrame, out_dir: Path, tables_dir: Path) -> List[Dict[str, Any]]:
    rq2b = df[df["rq"] == "RQ2b"]
    if rq2b.empty:
        return []
    order = ["distractor_0", "distractor_260", "distractor_920"]
    summary = summarize_by_task_and_condition(rq2b, order)
    summary.to_csv(tables_dir / "summary_rq2b.csv", index=False)

    tasks = [t for t in ["gsm8k", "triviaqa"] if t in summary["task"].unique()]
    fig, axes = plt.subplots(1, len(tasks), figsize=(6.0 * len(tasks), 4.2), dpi=300)
    if len(tasks) == 1:
        axes = [axes]

    x_labels = {"distractor_0": "0", "distractor_260": "~260", "distractor_920": "~920"}
    for ax, task in zip(axes, tasks):
        sub = summary[summary["task"] == task]
        x = np.arange(len(sub))
        bars = ax.bar(
            x,
            sub["accuracy_pct"],
            width=0.5,
            color=NAVY,
            alpha=0.85,
            label="Accuracy (%)",
        )
        for bar, val in zip(bars, sub["accuracy_pct"]):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 2.0,
                f"{val:.0f}%",
                ha="center",
                va="bottom",
                fontsize=9,
                color=NAVY,
                fontweight="bold",
            )
        ax.set_xticks(x)
        ax.set_xticklabels([x_labels.get(c, c) for c in sub["condition"]])
        ax.set_xlabel("Unrelated notes added (tokens)")
        ax.set_ylabel("Accuracy (%)", color=NAVY)
        ax.set_ylim(0, 115)
        ax.grid(True, axis="y")

        ax2 = ax.twinx()
        ax2.spines["top"].set_visible(False)
        ax2.plot(
            x,
            sub["mean_energy_mwh"],
            "s-",
            color=AMBER,
            linewidth=2,
            label="Mean energy (mWh)",
        )
        ax2.set_ylabel("Mean estimated energy (mWh)", color=AMBER)
        ax2.set_ylim(bottom=0, top=max(sub["mean_energy_mwh"].max() * 1.25, 10))
        ax.set_title(f"RQ2b ({task.upper()}): Distractor Context")

    fig.tight_layout()
    fig.savefig(out_dir / "fig4_rq2b_distractor_context.png")
    plt.close(fig)

    return summary.to_dict(orient="records")


def analyze_rq3(df: pd.DataFrame, out_dir: Path, tables_dir: Path) -> List[Dict[str, Any]]:
    rq3 = df[df["rq"] == "RQ3"]
    if rq3.empty:
        return []
    order = ["think_off_256", "think_off_2048", "think_on_256", "think_on_2048"]
    summary = summarize_by_task_and_condition(rq3, order)
    summary.to_csv(tables_dir / "summary_rq3.csv", index=False)

    tasks = [t for t in ["gsm8k", "triviaqa"] if t in summary["task"].unique()]
    fig, axes = plt.subplots(1, len(tasks), figsize=(6.2 * len(tasks), 4.3), dpi=300)
    if len(tasks) == 1:
        axes = [axes]

    pretty = {
        "think_off_256": "Off\n(256)",
        "think_off_2048": "Off\n(2048)",
        "think_on_256": "On\n(256)",
        "think_on_2048": "On\n(2048)",
    }
    colors = [SLATE, NAVY, AMBER, CRIMSON]

    for ax, task in zip(axes, tasks):
        sub = summary[summary["task"] == task]
        x = np.arange(len(sub))
        bars = ax.bar(x, sub["accuracy_pct"], width=0.55, color=colors[: len(sub)], alpha=0.88)
        for bar, val in zip(bars, sub["accuracy_pct"]):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 2.0,
                f"{val:.0f}%",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
            )
        ax.set_xticks(x)
        ax.set_xticklabels([pretty.get(c, c) for c in sub["condition"]])
        ax.set_ylabel("Accuracy (%)")
        ax.set_ylim(0, 115)
        ax.grid(True, axis="y")

        ax2 = ax.twinx()
        ax2.spines["top"].set_visible(False)
        ax2.plot(
            x,
            sub["mean_energy_mwh"],
            "D--",
            color="#111827",
            linewidth=1.8,
            label="Mean energy (mWh)",
        )
        ax2.set_ylabel("Mean estimated energy (mWh)")
        ax2.set_ylim(bottom=0, top=max(sub["mean_energy_mwh"].max() * 1.25, 10))
        ax.set_title(f"RQ3 ({task.upper()}): Thinking Mode vs. Budget")

    fig.tight_layout()
    fig.savefig(out_dir / "fig5_rq3_thinking_mode.png")
    plt.close(fig)

    return summary.to_dict(orient="records")


def _clean_nans(obj: Any) -> Any:
    if isinstance(obj, float) and np.isnan(obj):
        return None
    if isinstance(obj, dict):
        return {k: _clean_nans(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean_nans(v) for v in obj]
    return obj


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze experiment_results.csv and save figures.")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("figures"))
    parser.add_argument("--tables-dir", type=Path, default=None)
    args = parser.parse_args()

    setup_plot_style()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = args.tables_dir if args.tables_dir is not None else args.csv.parent
    tables_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(args.csv)
    print(f"Loaded {len(df)} rows from {args.csv}")

    total_mwh = float(df["energy_mwh"].sum())
    cpu_share = float(df["cpu_energy_mwh"].sum() / total_mwh * 100.0) if total_mwh > 0 else 0.0
    ram_share = float(df["ram_energy_mwh"].sum() / total_mwh * 100.0) if total_mwh > 0 else 0.0
    mean_power_w = float(df["avg_power_w"].mean()) if "avg_power_w" in df else 0.0
    print(
        f"Total energy={total_mwh:.1f} mWh, mean power={mean_power_w:.1f} W "
        f"(CPU={cpu_share:.1f}%, RAM={ram_share:.1f}%)"
    )

    regional_co2_g = {
        region: round((total_mwh / 1_000_000.0) * intensity, 4)
        for region, intensity in REGION_CARBON_G_PER_KWH.items()
    }

    report = {
        "total_rows": int(len(df)),
        "total_energy_mwh": round(total_mwh, 2),
        "mean_power_w": round(mean_power_w, 2),
        "cpu_energy_share_pct": round(cpu_share, 1),
        "ram_energy_share_pct": round(ram_share, 1),
        "regional_co2_grams_for_full_run": regional_co2_g,
        "rq1": analyze_rq1(df, args.out_dir, tables_dir),
        "rq2a": analyze_rq2a(df, args.out_dir, tables_dir),
        "rq2b": analyze_rq2b(df, args.out_dir, tables_dir),
        "rq3": analyze_rq3(df, args.out_dir, tables_dir),
    }

    summary_json = tables_dir / "summary_tables.json"
    summary_json.write_text(
        json.dumps(_clean_nans(report), indent=2, allow_nan=False), encoding="utf-8"
    )
    print(f"Saved summary to {summary_json} and figures to {args.out_dir}")


if __name__ == "__main__":
    main()
