from pathlib import Path
from typing import List

from src.config import DISTRACTOR_FILE

_DEFAULT_DISTRACTOR_PARAGRAPHS = [
    (
        "Public transit schedules in European cities typically adjust between weekday commuter "
        "peaks and weekend leisure travel. Bus routes serving suburban districts often switch to "
        "twenty-minute headways after nine in the evening while trunk tram lines maintain ten-minute "
        "intervals until midnight. Maintenance crews schedule rail grinding and overhead wire "
        "inspections during overnight windows when passenger volumes are lowest."
    ),
    (
        "Municipal libraries catalog physical holdings using standardized classification numbers "
        "so shelving staff can return borrowed volumes accurately. Reading rooms generally balance "
        "natural daylight from clerestory windows with low-glare desk lamps. Quiet study areas are "
        "separated from group collaboration tables by acoustic glass partitions and heavy carpeting "
        "that dampens ambient conversation."
    ),
    (
        "Urban parks rely on drought-tolerant perennials and native grasses to reduce irrigation "
        "demand during warm summer months. Arborists inspect mature street trees each spring for "
        "storm damage, fungal growth, and root clearance around underground utility conduits. "
        "Permeable gravel pathways allow rainwater to infiltrate directly into the soil instead of "
        "overloading storm drains."
    ),
    (
        "Small community bakeries organize their morning production around fermentation timelines. "
        "Sourdough loaves mixed the previous afternoon rest overnight in cool retarder cabinets, "
        "developing structure before scoring and steam baking at dawn. Cooling racks are spaced to "
        "allow steady airflow so crusts remain crisp while interior crumb moisture stabilizes."
    ),
    (
        "Regional weather stations record air temperature, barometric pressure, relative humidity, "
        "wind speed, and precipitation at regular ten-minute intervals. Automated sensors undergo "
        "annual calibration checks against reference instruments to prevent gradual drift. Historical "
        "logs are archived in plain tabular formats so hydrologists and agronomists can compare "
        "seasonal anomalies across decades."
    ),
    (
        "Coastal ferry operators coordinate docking windows with local tide tables and harbor "
        "traffic advisories. Vehicle decks are loaded symmetrically to preserve vessel trim during "
        "open-water crossings. Routine hull inspections and lifeboat drills follow maritime safety "
        "calendars audited by port authorities throughout the operating year."
    ),
    (
        "Botanical conservatories maintain distinct climate zones under a single glass roof by "
        "combining automated ridge vents, retractable shade cloths, and misting nozzles. Horticulturists "
        "track soil pH and leaf coloration to adjust mineral nutrients without over-fertilizing "
        "delicate fern collections. Visitor paths loop gently to keep foot traffic off root beds."
    ),
    (
        "University workshop spaces store hand tools on labeled shadow boards so students can spot "
        "missing items before closing time. Workbench vises, calipers, and safety glasses are checked "
        "weekly by lab technicians. Clear floor markings separate woodworking benches from electronics "
        "soldering stations to keep fine dust away from circuit assemblies."
    ),
    (
        "Bicycle repair cooperatives stock common consumables such as inner tubes, brake pads, "
        "shift cables, and chain lubricants in labeled bins. Volunteers guide riders through basic "
        "wheel truing and derailleur indexing rather than completing the repair for them. Seasonal "
        "clinics before autumn focus on mudguard installation and rechargeable lighting checks."
    ),
    (
        "Historic brick warehouses converted into studio spaces often retain timber roof trusses "
        "and cast-iron columns while adding modern insulation behind interior wall linings. Secondary "
        "glazing frames reduce street noise without altering protected facade proportions. Shared "
        "courtyards provide bicycle parking and sheltered benches for building tenants."
    ),
]


def load_distractor_paragraphs(path: Path = DISTRACTOR_FILE) -> List[str]:
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if paragraphs:
            return paragraphs
    return list(_DEFAULT_DISTRACTOR_PARAGRAPHS)


def _approx_words_for_tokens(target_tokens: int) -> int:
    return max(0, int(round(target_tokens * 0.74)))


def build_unrelated_notes(target_tokens: int, seed_offset: int = 0) -> str:
    if target_tokens <= 0:
        return ""
    paragraphs = load_distractor_paragraphs()
    target_words = _approx_words_for_tokens(target_tokens)
    words: List[str] = []
    idx = seed_offset % len(paragraphs)
    while len(words) < target_words:
        words.extend(paragraphs[idx % len(paragraphs)].split())
        idx += 1
    return " ".join(words[:target_words])


def build_rq1_prompt(target_prompt_tokens: int, variant_index: int = 0) -> str:
    instruction = (
        f"Note set #{variant_index + 1}. Based on the reference notes below, write a detailed, "
        "step-by-step plain-text summary covering every operational detail mentioned, expanding "
        "each point into full sentences without stopping early."
    )
    body_tokens = max(0, target_prompt_tokens - 38)
    notes = build_unrelated_notes(body_tokens, seed_offset=variant_index)
    if notes:
        return f"{instruction}\n\nReference notes:\n{notes}"
    return instruction


def build_task_prompt(
    task: str,
    question: str,
    word_limit: int = 0,
    distractor_tokens: int = 0,
    distractor_offset: int = 0,
) -> str:
    task_key = task.lower().strip()
    if task_key == "gsm8k":
        base_instruction = (
            "Solve the following math problem. End your reply with the final number."
        )
    elif task_key == "triviaqa":
        base_instruction = (
            "Answer the following factual question directly and concisely."
        )
    else:
        raise ValueError(f"Unknown task: {task}")

    if word_limit > 0:
        base_instruction += f" Answer in at most {word_limit} words."

    if distractor_tokens <= 0:
        return f"{base_instruction}\n\nQuestion: {question}"

    half_tokens = distractor_tokens // 2
    before_notes = build_unrelated_notes(half_tokens, seed_offset=distractor_offset)
    after_notes = build_unrelated_notes(
        distractor_tokens - half_tokens, seed_offset=distractor_offset + 5
    )

    return (
        f"{base_instruction}\n"
        "Ignore the unrelated background notes before and after the question.\n\n"
        f"[Unrelated notes - part 1]\n{before_notes}\n\n"
        f"Question: {question}\n\n"
        f"[Unrelated notes - part 2]\n{after_notes}"
    )
