"""Read-only diagnostics; never change forecasts or select a new model."""
import math
from datetime import datetime
from zoneinfo import ZoneInfo
from .inflow_seasons import season_key, event_scores

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def metrics(rows):
    valid = [r for r in rows if r["status"] == "verified"
             and all(isinstance(r.get(k), (int, float))
                     and not isinstance(r[k], bool) and math.isfinite(r[k])
                     for k in ("prediction", "actual"))]
    errors = [r["prediction"] - r["actual"] for r in valid]
    n = len(errors)
    return {"forecasts": len(rows), "scored": n,
            "mae": sum(map(abs, errors)) / n if n else None,
            "rmse": math.sqrt(sum(e * e for e in errors) / n) if n else None,
            "bias": sum(errors) / n if n else None,
            "max_absolute_error": max(map(abs, errors)) if n else None}


def diagnostics(rows):
    """Source age is measured at issue day, not target day; time is Vietnam."""
    groups = {"publication": {}, "source_age": {}, "season": {}}
    enriched = []
    for row in rows:
        item = dict(row)
        issued = datetime.fromisoformat(row["issued_at"]).astimezone(VN)
        scheduled = issued.replace(hour=7, minute=30, second=0, microsecond=0)
        delay = (issued - scheduled).total_seconds()
        timing = "early" if delay < 0 else "on_time_window" if delay <= 900 else "late"
        age = (issued.date() - datetime.fromisoformat(row["source_day"]).date()).days
        item.update(source_age_days=age, publication_group=timing,
                    delay_seconds=delay)
        if metrics([row])["scored"]:
            item["signed_error"] = row["prediction"] - row["actual"]
            item["absolute_error"] = abs(item["signed_error"])
        enriched.append(item)
        groups["publication"].setdefault(timing, []).append(item)
        groups["source_age"].setdefault(f"D-{age}", []).append(item)
        groups["season"].setdefault(season_key(row["target_day"]) or "outside_oct_mar", []).append(item)
    scored = [r for r in enriched if "absolute_error" in r]
    worst = sorted(scored, key=lambda r: (-r["absolute_error"], r["target_day"]))[:5]
    total = sum(r["absolute_error"] for r in scored)
    return {
        "timing_definition": "07:30 through 07:45 Vietnam; later is late",
        "groups": {key: {name: metrics(items) for name, items in values.items()}
                   for key, values in groups.items()},
        "worst_days": worst,
        "top3_absolute_error_share": (
            sum(r["absolute_error"] for r in worst[:3]) / total if total else None),
        "series": enriched,
        "priority_season_definition": "Target day October 1 through March 31; not issue day",
        "season_details": {name: {
            "publication": {timing: metrics([r for r in items if r["publication_group"] == timing])
                            for timing in sorted({r["publication_group"] for r in items})},
            "source_age": {age: metrics([r for r in items if r["source_age_days"] == age])
                           for age in sorted({r["source_age_days"] for r in items})},
            "high_day_metrics": metrics([r for r in items if "absolute_error" in r and r["actual"] > 300]),
            "events": event_scores([r for r in items if "absolute_error" in r]),
        } for name, items in groups["season"].items()},
        "event_definition": "Consecutive scored days with actual Qve >300 m3/s; research threshold, not operating limit; peak shift only within observed event",
        "limitations": [
            "Group scores use different dates; they do not establish causal improvements.",
            "verified is a software validation, not an independent hydrological audit.",
            "Historical production availability before revision tracking is not proven.",
        ],
    }
