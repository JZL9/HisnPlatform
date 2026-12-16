from domains.controls import SCORED_CONTROLS

SCORE_VERSION = "2026.12-3"
MIN_COVERAGE_PERCENT = 60


def compute(observations):
    latest = {}
    for observation in observations:
        if observation.control in SCORED_CONTROLS:
            latest[observation.control] = observation
    total = sum(control.weight for control in SCORED_CONTROLS.values())
    applicable = 0
    assessed = 0
    earned = 0
    breakdown = []
    for code, control in SCORED_CONTROLS.items():
        observation = latest.get(code)
        result = observation.result if observation else "unknown"
        if result != "not_applicable":
            applicable += control.weight
        if result in ("pass", "fail"):
            assessed += control.weight
            if result == "pass":
                earned += control.weight
        breakdown.append({"control": code, "title": control.title, "weight": control.weight, "result": result})
    coverage = round(assessed * 100 / applicable) if applicable else 0
    score = round(earned * 100 / assessed) if assessed and coverage >= MIN_COVERAGE_PERCENT else None
    return {
        "version": SCORE_VERSION,
        "score": score,
        "coverage": coverage,
        "earned": earned,
        "assessed": assessed,
        "applicable": applicable,
        "total": total,
        "withheld": score is None,
        "breakdown": breakdown,
    }
