"""User-defined October–March priority window, not a climatological claim."""
from datetime import date


def season_key(day):
    day = date.fromisoformat(day) if isinstance(day, str) else day
    if 4 <= day.month <= 9:
        return None
    year = day.year if day.month >= 10 else day.year - 1
    return f"{year}-{year + 1}"


def season_bounds(year):
    return date(year, 10, 1), date(year + 1, 4, 1)


def event_scores(rows, threshold=300):
    """Consecutive observed high days; missing days split events. Daily, not instant peaks."""
    events = []
    for row in sorted(rows, key=lambda r: r["target_day"]):
        day = date.fromisoformat(row["target_day"])
        if row["actual"] <= threshold:
            continue
        if not events or (day - date.fromisoformat(events[-1][-1]["target_day"])).days != 1:
            events.append([])
        events[-1].append(row)
    result = []
    for group in events:
        actual_peak = max(group, key=lambda r: r["actual"])
        predicted_peak = max(group, key=lambda r: r["prediction"])
        result.append({"start": group[0]["target_day"], "end": group[-1]["target_day"],
            "days": len(group), "mae": sum(abs(r["prediction"]-r["actual"]) for r in group)/len(group),
            "mean_underforecast": sum(max(0, r["actual"]-r["prediction"]) for r in group)/len(group),
            "actual_peak_day": actual_peak["target_day"], "actual_peak_daily_qve": actual_peak["actual"],
            "predicted_at_actual_peak": actual_peak["prediction"],
            "peak_shift_days_within_event": (date.fromisoformat(predicted_peak["target_day"])
                - date.fromisoformat(actual_peak["target_day"])).days})
    return result
