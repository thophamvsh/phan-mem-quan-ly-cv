"""Explicit rainfall windows; never infer a historical row's convention."""
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

VN = ZoneInfo("Asia/Ho_Chi_Minh")
RAIN_PERIOD_METADATA = {
    "timezone": "Asia/Ho_Chi_Minh",
    "historical_row_convention": "unresolved_without_source_provenance",
    "automatic_daily_sync": "verified end-labelled 10-minute samples: (00:00 D, 00:00 D+1], split into <=12h requests",
    "realtime_display": "most recent 19:00 through now",
    "excel_import": "source-specific; verify convention and effective dates",
    "sample_timestamp_semantics": "must be verified before interval aggregation",
    "zero": "observed_no_rain",
    "null": "missing",
    "finalized_is_not_coverage_proof": True,
}


def rain_window(day, convention):
    """Date labels the ENDING day for the 19-to-19 convention."""
    if convention == "calendar_00_24":
        start = datetime.combine(day, time.min, VN)
        return start, start + timedelta(days=1)
    if convention == "hydrological_19_19_end_day":
        end = datetime.combine(day, time(19), VN)
        return end - timedelta(days=1), end
    raise ValueError("Explicit verified rainfall convention required")


def summarize_intervals(intervals, start, end, *, contract_verified=False):
    """Pure, opt-in check of verified 10-minute intervals, not raw timestamps.

    Accept exact intervals covering [start,end); an end-labelled sample at
    midnight D+1 belongs to day D. Missing/invalid/overlapping data is not zero.
    No database writes and no fallback to legacy daily totals.
    """
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("Aware positive time window required")
    step = timedelta(minutes=10)
    seconds = (end-start).total_seconds()
    if seconds % 600:
        raise ValueError("Window must span whole ten-minute intervals")
    expected = int(seconds // 600)
    result = {"window_start": start.isoformat(), "window_end": end.isoformat(),
              "expected_intervals": expected, "valid_intervals": 0,
              "complete": False, "rainfall_mm": None}
    if not contract_verified:
        return {**result, "reason": "unverified_sample_contract"}
    slots = {}
    invalid = False
    for row in intervals:
        left, right = row["interval_start"], row["interval_end"]
        if left.tzinfo is None or right.tzinfo is None or right <= left:
            invalid = True
            continue
        if right <= start or left >= end:
            continue
        if left < start or right > end or right-left != step or (left-start).total_seconds() % 600:
            invalid = True
            continue
        if left in slots:
            invalid = True
            continue
        slots[left] = None
        value = row.get("rainfall_mm")
        try:
            value = None if value is None or isinstance(value, bool) else Decimal(str(value))
        except (InvalidOperation, ValueError):
            value = None
        if row.get("status") == "valid" and value is not None and value.is_finite() and value >= 0:
            slots[left] = value
    values = [v for v in slots.values() if v is not None]
    complete = not invalid and len(values) == expected
    return {**result, "valid_intervals": len(values), "complete": complete,
            "rainfall_mm": float(sum(values, Decimal(0))) if complete else None,
            "reason": "complete" if complete else "missing_invalid_or_overlapping_intervals"}
