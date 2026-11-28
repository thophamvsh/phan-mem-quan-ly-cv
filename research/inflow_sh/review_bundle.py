"""Read-only review of a hashed Orange Pi export; never accesses a database."""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from thongsothuyvan.inflow_b0_reporting import diagnostics

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def review(folder):
    hashes = {}
    for line in (folder / "SHA256SUMS.txt").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        path = (folder / name).resolve()
        if path.parent != folder.resolve():
            raise ValueError("Manifest path outside bundle")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Checksum mismatch: {name}")
        hashes[path.name] = actual
    required = {"source.json", "forecast-records.json", "b0-report.json"}
    if not required.issubset(hashes):
        raise ValueError("Manifest incomplete")
    source = load(folder / "source.json")
    b0 = diagnostics(load(folder / "b0-report.json")["results"])
    revisions = {r["pk"]: r["fields"] for r in load(folder / "forecast-records.json")
                 if r["model"] == "thongsothuyvan.rainforecastrevision"}
    audits = {p.stem: load(p)["issues"] for p in sorted(folder.glob("v2-*.json"))}
    if len(audits) != 6 or any(f"{name}.json" not in hashes for name in audits):
        raise ValueError("Six hashed point audits required")
    common = set.intersection(*[
        {r["target_day"] for r in rows if r["joinable_under_daily_availability_assumption"]}
        for rows in audits.values()])
    event = []
    for row in b0["series"]:
        if not "2026-11-08" <= row["target_day"] <= "2026-11-12":
            continue
        issue = datetime.fromisoformat(row["issued_at"]).astimezone(VN)
        prior = str(issue.date() - timedelta(days=1))
        points = {}
        for name, items in audits.items():
            match = next((r for r in items if r["target_day"] == row["target_day"]), None)
            rev = revisions.get(match.get("revision_id")) if match else None
            if rev and datetime.fromisoformat(rev["received_at"]) <= issue:
                points[name] = {"revision_id": match["revision_id"],
                    "received_at": rev["received_at"], "usable_in_audit": match["forecast_usable"],
                    "daily_forecast": [d for d in rev["data"]["daily"]
                        if d["date"] in (str(issue.date()), row["target_day"])]}
            else:
                points[name] = {"unavailable": True}
        rain = [r for r in source["rain"]
                if str(datetime.fromisoformat(r["Thoi_gian"]).astimezone(VN).date()) == prior]
        event.append({**row, "prior_day": prior,
            "source_qve_records": [r for r in source["hydrology"] if r["ngay"] == row["source_day"]],
            "prior_day_observed_rain_not_proven_asof": rain, "forecast_points": points})
    return {"source_hashes": hashes, "b0": b0,
            "six_point_joinable_target_days_under_assumptions": sorted(common),
            "event_review": event, "production_ready": False,
            "limitations": ["Observed rain export has no receipt time or per-row window provenance.",
                "Current production timestamps do not reconstruct earlier revisions.",
                "Daily forecasts are full days, not remaining rainfall after 07:30.",
                "Matched audits refer to scheduled 07:30, not a reconstruction of late issue inputs.",
                "No historical predictions or production data modified."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = review(args.bundle)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps({"b0_groups": result["b0"]["groups"],
                      "common_days": result["six_point_joinable_target_days_under_assumptions"]}))
