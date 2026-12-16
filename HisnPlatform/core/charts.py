"""Small server-rendered charts for the dashboard.

Every chart is plain SVG geometry computed here and drawn by a template with CSS classes,
so it works under the strict CSP (no inline style, no script) and in light, dark and RTL.
Status colours always come with a text label; each chart also has a table view.
"""
from datetime import timedelta

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

SEVERITIES = (
    ("critical", _("Critical")),
    ("high", _("High")),
    ("medium", _("Medium")),
    ("low", _("Low")),
)


def tone(score):
    """The status a 0-100 score reads as, with its plain-words verdict."""
    if score is None:
        return None
    if score >= 80:
        return {"tone": "good", "label": _("Strong")}
    if score >= 60:
        return {"tone": "warning", "label": _("Fair")}
    if score >= 40:
        return {"tone": "serious", "label": _("Weak")}
    return {"tone": "critical", "label": _("At risk")}


def meter(value, maximum=100):
    """A ratio as a width out of 100 (the meter's viewBox)."""
    if not maximum:
        return 0
    return max(0, min(100, round(value * 100 / maximum, 1)))


def severity_split(counts, width=1000, gap=6):
    """A tall segmented bar of open issues by severity. Empty segments are dropped."""
    total = sum(counts.get(key) or 0 for key, _label in SEVERITIES)
    parts, legend = [], []
    for key, label in SEVERITIES:
        legend.append({"key": key, "label": label, "count": counts.get(key) or 0})
    if not total:
        return {"total": 0, "segments": [], "legend": legend}
    shown = [row for row in legend if row["count"]]
    usable = width - gap * (len(shown) - 1)
    x = 0.0
    for row in shown:
        w = usable * row["count"] / total
        parts.append({**row, "x": round(x, 2), "width": round(max(w, 2), 2)})
        x += w + gap
    return {"total": total, "segments": parts, "legend": legend}


def score_trend(domain_runs, weeks=12, width=600, height=150, pad_x=8, pad_top=10, pad_bottom=10):
    """Weekly workspace score: the average of each domain's latest score at the end of each week.

    domain_runs maps each domain to its scored runs (objects with .score and .created_at).
    Returns None when there are fewer than two weeks with a score, so a lone number is not drawn as a line.
    """
    now = timezone.now()
    runs = {key: sorted(values, key=lambda run: run.created_at) for key, values in domain_runs.items() if values}
    if not runs:
        return None
    points = []
    for index in range(weeks - 1, -1, -1):
        cutoff = now - timedelta(weeks=index)
        latest = []
        for values in runs.values():
            before = [run.score for run in values if run.created_at <= cutoff]
            if before:
                latest.append(before[-1])
        if latest:
            points.append({"date": cutoff.date(), "value": round(sum(latest) / len(latest))})
    if len(points) < 2:
        return None
    span_x = width - pad_x * 2
    span_y = height - pad_top - pad_bottom
    step = span_x / (len(points) - 1)
    for index, point in enumerate(points):
        point["x"] = round(pad_x + index * step, 2)
        point["y"] = round(pad_top + span_y * (1 - point["value"] / 100), 2)
        point["hit_x"] = round(point["x"] - step / 2, 2)
        point["hit_w"] = round(step, 2)
    line = " ".join(f"{'M' if i == 0 else 'L'}{p['x']},{p['y']}" for i, p in enumerate(points))
    bottom = height - pad_bottom
    area = f"{line} L{points[-1]['x']},{bottom} L{points[0]['x']},{bottom} Z"
    grid = [{"y": round(pad_top + span_y * (1 - level / 100), 2), "level": level} for level in (0, 50, 100)]
    first, last = points[0], points[-1]
    return {
        "width": width, "height": height, "points": points, "line": line, "area": area, "grid": grid,
        "first": first, "last": last, "change": last["value"] - first["value"],
    }


def fortress(score, width=400, rows=5, row_height=20, gap=3, merlons=7):
    """The score as a wall: five rows of stones, two points per stone (a half stone is one point).

    Stones fill from the bottom row up, so the wall is an exact unit chart of the score. Battlements
    appear on top once the score reads as Strong. Rows alternate full and offset courses like real masonry.
    """
    if score is None:
        return None
    stone = width / 10
    merlon_height = 16
    top = merlon_height + gap
    height = top + rows * (row_height + gap)
    stones, points = [], 0
    for row in range(rows):
        y = height - (row + 1) * (row_height + gap)
        if row % 2 == 0:
            pieces = [(index * stone, stone, 2) for index in range(10)]
        else:
            half = stone / 2
            pieces = [(0, half, 1)] + [(half + index * stone, stone, 2) for index in range(9)] + [(width - half, half, 1)]
        for column, (x, w, value) in enumerate(pieces):
            filled = max(0, min(value, score - points))
            points += value
            inner = w - gap
            stones.append({
                "x": f"{x + gap / 2:.1f}", "y": f"{y:.1f}", "w": f"{inner:.1f}", "h": row_height,
                "on": filled == value, "row": row, "col": min(column, 9), "value": value,
                # A stone the score only half reaches is drawn half filled, so every score is exact.
                "part_w": f"{inner * filled / value:.1f}" if 0 < filled < value else "",
            })
    merlon_width = 32
    spacing = (width - merlons * merlon_width) / (merlons - 1)
    battlements = [{"x": f"{index * (merlon_width + spacing):.1f}", "w": merlon_width} for index in range(merlons)]
    return {
        "width": width, "height": f"{height:.0f}", "stones": stones, "merlons": battlements,
        "merlon_height": merlon_height, "crowned": score >= 80,
    }
