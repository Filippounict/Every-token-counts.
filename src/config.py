from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
FIGURES_DIR = PROJECT_ROOT / "figures"

GSM8K_FILE = DATA_DIR / "gsm8k_100.jsonl"
TRIVIAQA_FILE = DATA_DIR / "triviaqa_100.jsonl"
DISTRACTOR_FILE = DATA_DIR / "distractor_notes.txt"

MODEL_NAME = "qwen3:1.7b"
OLLAMA_BASE_URL = "http://localhost:11434"
TEMPERATURE = 0.0
SEED = 42
REQUEST_TIMEOUT_SEC = 180

COUNTRY_ISO = "DEU"
IDLE_BASELINE_SEC = 5
CODECARBON_MEASURE_SECS = 1

# Reference grid intensities (gCO2eq / kWh) for regional comparison
REGION_CARBON_G_PER_KWH = {
    "SWE": 36.0,
    "DEU": 380.0,
    "IND": 710.0,
}

# RQ1: prompt length x answer cap (thinking off)
RQ1_PROMPT_TARGETS = [64, 256, 1024]
RQ1_ANSWER_CAPS = [32, 128, 256]

# RQ2a: token caps and prompt word limits (thinking off)
RQ2A_TOKEN_CAPS = [32, 64, 128, 256]
RQ2A_WORD_LIMITS = [15, 60]
RQ2A_WORD_LIMIT_MAX_TOKENS = 256

# RQ2b: unrelated notes around the question (thinking off, cap 256)
RQ2B_DISTRACTOR_TARGETS = [0, 260, 920]
RQ2B_MAX_TOKENS = 256

# RQ3: thinking off vs. on; token budget 256 vs. 2048
RQ3_CONDITIONS = [
    {"condition": "think_off_256", "think": False, "num_predict": 256},
    {"condition": "think_off_2048", "think": False, "num_predict": 2048},
    {"condition": "think_on_256", "think": True, "num_predict": 256},
    {"condition": "think_on_2048", "think": True, "num_predict": 2048},
]

RUN_PRESETS = {
    "quick": {"items_per_task": 5, "repeats": 1, "rq1_repeats": 2},
    "medium": {"items_per_task": 25, "repeats": 2, "rq1_repeats": 3},
    "full": {"items_per_task": 100, "repeats": 3, "rq1_repeats": 3},
}
