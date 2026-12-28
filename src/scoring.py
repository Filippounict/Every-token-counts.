import re
import string
from typing import Iterable, Optional, Tuple

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_NUMBER_RE = re.compile(r"-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?")
_ARTICLES_RE = re.compile(r"\b(a|an|the)\b", flags=re.IGNORECASE)


def strip_thinking_tags(text: str) -> str:
    if not text:
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", text)
    if "<think>" in cleaned.lower():
        idx = cleaned.lower().find("<think>")
        cleaned = cleaned[:idx]
    return cleaned.strip()


def extract_final_number(text: str) -> Optional[float]:
    visible = strip_thinking_tags(text)
    if not visible:
        return None
    matches = _NUMBER_RE.findall(visible)
    if not matches:
        return None
    last_raw = matches[-1].replace(",", "")
    try:
        return float(last_raw)
    except ValueError:
        return None


def score_gsm8k(response_text: str, gold_answer: str) -> Tuple[int, str]:
    pred = extract_final_number(response_text)
    if pred is None:
        return 0, ""

    gold_clean = str(gold_answer).replace(",", "").strip()
    try:
        gold_val = float(gold_clean)
    except ValueError:
        return 0, str(pred)

    is_correct = 1 if abs(pred - gold_val) < 1e-6 else 0
    pred_str = str(int(pred)) if pred.is_integer() else str(pred)
    return is_correct, pred_str


def normalize_text(text: str) -> str:
    visible = strip_thinking_tags(text).lower()
    trans = str.maketrans(string.punctuation, " " * len(string.punctuation))
    visible = visible.translate(trans)
    visible = _ARTICLES_RE.sub(" ", visible)
    return " ".join(visible.split())


def score_triviaqa(response_text: str, gold_aliases: Iterable[str]) -> Tuple[int, str]:
    norm_pred = normalize_text(response_text)
    if not norm_pred:
        return 0, ""

    padded_pred = f" {norm_pred} "
    for alias in gold_aliases:
        norm_alias = normalize_text(alias)
        if not norm_alias:
            continue
        if f" {norm_alias} " in padded_pred:
            return 1, norm_alias

    return 0, norm_pred[:80]


def score_response(task: str, response_text: str, gold_answer: str, aliases=None) -> Tuple[int, str]:
    task_key = task.lower().strip()
    if task_key == "gsm8k":
        return score_gsm8k(response_text, gold_answer)
    if task_key == "triviaqa":
        alias_list = list(aliases) if aliases else [gold_answer]
        return score_triviaqa(response_text, alias_list)
    raise ValueError(f"Unknown task: {task}")
