"""Inspect a frozen production snapshot without DB writes or provider calls."""
import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path


def audit(source, start, end):
    if source.get("schema_version") != "sh-production-source-v2" or source.get("qve_source") != "ThongsoSanxuat.cot_i":
        raise ValueError("A new production-source snapshot is required; legacy hydrology is rejected")
    if end < start or (end - start).days > 3660:
        raise ValueError("Invalid audit range (maximum 3661 days)")
    grouped = defaultdict(list)
    for row in source["hydrology"]:
        grouped[row["ngay"]].append(row)
    days = []
    current = start
    while current <= end:
        rows = grouped[current.isoformat()]
        value = rows[0].get("qve") if len(rows) == 1 else None
        valid = (isinstance(value, (int, float)) and not isinstance(value, bool)
                 and math.isfinite(value) and value >= 0)
        status = "missing" if not rows else "duplicate" if len(rows) > 1 else "valid" if valid else "invalid"
        days.append({"day": current.isoformat(), "status": status, "records": rows})
        current += timedelta(days=1)
    return {"range": [str(start), str(end)], "days": days,
            "counts": {s: sum(r["status"] == s for r in days)
                       for s in ("valid", "missing", "duplicate", "invalid")},
            "exported_at": source.get("exported_at"),
            "availability_basis": source.get("availability_basis"),
            "limitations": ["Valid numeric data is not independent physical verification.",
                            "Review original production records and rainfall before accepting extremes.",
                            "This audit does not establish historical as-of availability or training readiness."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    result = audit(json.loads(raw), args.start, args.end)
    result["source_sha256"] = hashlib.sha256(raw).hexdigest()
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=True, indent=2, allow_nan=False)
    print(json.dumps(result["counts"]))


if __name__ == "__main__":
    main()
