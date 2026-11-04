"""Read-only local inventory; never fetch providers or manufacture hindcasts."""

import json
import math
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def finite(value):
    try:
        return (
            value is not None
            and math.isfinite(float(value))
            and float(value) >= 0
        )
    except (ValueError, TypeError):
        return False


def day(value):
    return (
        value.astimezone(VN).date() if isinstance(value, datetime) else value
    )


def clusters(wet_days, observed_days, dry_gap):
    """Candidate episodes; missing days cannot establish a dry separation."""
    result = []
    for current in sorted(wet_days):
        if result:
            previous = result[-1][-1]
            gap = (current - previous).days - 1
            known = all(
                previous + timedelta(days=i) in observed_days
                for i in range(1, gap + 1)
            )
            if gap < dry_gap or not known:
                result[-1].append(current)
                continue
        result.append([current])
    return result


class Command(BaseCommand):
    help = "Inventory SH v2 as-of forecasts and candidate rain episodes (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)
        parser.add_argument(
            "--location-code",
            default="songhinh",
            help="Audit ONE SH point; default is the original dam point, not a multi-point readiness audit",
        )

    def handle(self, *args, **options):
        from thongsothuyvan.models import (
            ThongSoThuyVanThucTe,
            ThongsoSanxuat,
            TramDoMuaVrain,
        )
        from thongsothuyvan.inflow_forecasting import RAIN_FIELDS
        from thongsothuyvan.rain_forecast_models import (
            RainForecastFetch,
            RainForecastLocation,
            RainForecastRevision,
        )
        from thongsothuyvan.vrain_history_models import (
            VrainSourceSample,
            VrainRainfallInterval,
        )

        if connection.vendor != "postgresql":
            raise CommandError(
                "Requires PostgreSQL repeatable-read, read-only snapshot"
            )
        if Path(options["output"]).exists():
            raise CommandError("Refusing to overwrite output")
        now = timezone.now()
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                )
            hydro = list(
                ThongSoThuyVanThucTe.objects.filter(nha_may="songhinh").values(
                    "id", "ngay", "qve", "created_at", "updated_at"
                )
            )
            production = list(
                ThongsoSanxuat.objects.filter(nha_may="songhinh").values(
                    "thoi_gian", "cot_j"
                )
            )
            rain = list(
                TramDoMuaVrain.objects.values(
                    "Thoi_gian", "sync_status", *RAIN_FIELDS
                )
            )
            locations = list(
                RainForecastLocation.objects.filter(
                    plant="songhinh", code=options["location_code"]
                ).values("id", "code", "latitude", "longitude", "enabled")
            )
            revisions = list(
                RainForecastRevision.objects.filter(
                    location__plant="songhinh",
                    location__code=options["location_code"],
                )
                .order_by("received_at", "pk")
                .values()
            )
            fetches = list(
                RainForecastFetch.objects.filter(
                    location__plant="songhinh",
                    location__code=options["location_code"],
                )
                .order_by("finished_at", "pk")
                .values()
            )
            samples = list(
                VrainSourceSample.objects.filter(
                    station__plant="songhinh"
                ).values("source_timestamp", "data")
            )
            intervals = VrainRainfallInterval.objects.filter(
                station__plant="songhinh"
            ).count()
        # All subsequent computation is outside the consistent database snapshot.
        if len(locations) != 1:
            raise CommandError(
                "Expected one SH point matching --location-code"
            )
        hd, pd, rd = defaultdict(list), defaultdict(list), defaultdict(list)
        for row in hydro:
            hd[row["ngay"]].append(row)
        for row in production:
            pd[day(row["thoi_gian"])].append(row)
        for row in rain:
            rd[day(row["Thoi_gian"])].append(row)
        rev_by_id = {r["id"]: r for r in revisions}
        loc_by_id = {r["id"]: r for r in locations}
        successes = [
            f
            for f in fetches
            if f["status"] == "success"
            and f["finished_at"]
            and f["revision_id"] in rev_by_id
        ]
        start = min(hd)
        end = now.astimezone(VN).date()
        if now.astimezone(VN).time() < time(7, 30):
            end -= timedelta(days=1)
        issues = []
        current = start
        while current <= end:
            issued = datetime.combine(current, time(7, 30), VN)
            target = current + timedelta(days=1)
            eligible = [
                f
                for f in successes
                if f["finished_at"] <= issued
                and rev_by_id[f["revision_id"]]["received_at"] <= issued
            ]
            selected = (
                max(eligible, key=lambda f: (f["finished_at"], f["id"]))
                if eligible
                else None
            )
            row = {
                "issue_time": issued,
                "target_day": target,
                "forecast_reasons": [],
            }
            if selected:
                rev = rev_by_id[selected["revision_id"]]
                location = loc_by_id[rev["location_id"]]
                row.update(
                    revision_id=rev["id"],
                    fetch_id=selected["id"],
                    received_at=rev["received_at"],
                    checked_at=selected["finished_at"],
                )
                data = rev["data"]
                if (
                    data.get("requested_latitude"),
                    data.get("requested_longitude"),
                ) != (
                    float(location["latitude"]),
                    float(location["longitude"]),
                ):
                    row["forecast_reasons"].append("coordinate_mismatch")
                if issued - selected["finished_at"] > timedelta(hours=6):
                    row["forecast_reasons"].append(
                        "last_success_older_than_6h"
                    )
                if issued - rev["received_at"] > timedelta(hours=24):
                    row["forecast_reasons"].append("revision_older_than_24h")
                daily = {r["date"]: r for r in data.get("daily", [])}
                for offset in (0, 1):
                    date = current + timedelta(days=offset)
                    if not finite(
                        daily.get(date.isoformat(), {}).get("precipitation")
                    ):
                        row["forecast_reasons"].append(
                            f"missing_daily_Dplus{offset}"
                        )
                    begin = datetime.combine(date, time(), VN)
                    spans = {}
                    for item in data.get("hourly", []):
                        left = datetime.fromisoformat(item["valid_start"])
                        right = datetime.fromisoformat(item["valid_end"])
                        if (
                            left >= begin
                            and right <= begin + timedelta(days=1)
                            and finite(item.get("precipitation"))
                        ):
                            spans[(left, right)] = item["precipitation"]
                    expected = {
                        (
                            begin + timedelta(hours=h),
                            begin + timedelta(hours=h + 1),
                        )
                        for h in range(24)
                    }
                    row[f"hourly_Dplus{offset}_hours"] = len(
                        expected.intersection(spans)
                    )
                    if not expected.issubset(spans):
                        row["forecast_reasons"].append(
                            f"incomplete_hourly_Dplus{offset}"
                        )
            else:
                row["forecast_reasons"].append("no_forecast_received_asof")
            labels = hd.get(target, [])
            past = hd.get(current - timedelta(days=1), [])
            row["label_valid"] = len(labels) == 1 and finite(labels[0]["qve"])
            row["label_status"] = (
                "valid"
                if row["label_valid"]
                else (
                    "target_not_ended"
                    if datetime.combine(target + timedelta(days=1), time(), VN)
                    > now
                    else "missing_or_invalid"
                )
            )
            row["past_qve_valid"] = len(past) == 1 and finite(past[0]["qve"])
            row["past_qve_current_version_known_asof"] = (
                row["past_qve_valid"]
                and max(past[0]["created_at"], past[0]["updated_at"]) <= issued
            )
            prod = pd.get(current - timedelta(days=1), [])
            row["qcm_valid"] = len(prod) == 1 and finite(prod[0]["cot_j"])
            rains = rd.get(current - timedelta(days=1), [])
            row["rain_six_fields_valid"] = len(rains) == 1 and all(
                finite(rains[0][f]) for f in RAIN_FIELDS
            )
            row["forecast_usable"] = not row["forecast_reasons"]
            row["joinable_under_daily_availability_assumption"] = all(
                (
                    row["forecast_usable"],
                    row["label_valid"],
                    row["past_qve_valid"],
                    row["qcm_valid"],
                    row["rain_six_fields_valid"],
                )
            )
            issues.append(row)
            current += timedelta(days=1)
        observed = {
            d
            for d, rows in rd.items()
            if len(rows) == 1
            and all(finite(rows[0][f]) for f in RAIN_FIELDS)
            and start <= d <= end
        }
        event_results = {}
        joined_targets = {
            r["target_day"]
            for r in issues
            if r["joinable_under_daily_availability_assumption"]
        }
        for threshold in (1, 5, 10):
            wet = {
                d
                for d in observed
                if max(float(rd[d][0][f]) for f in RAIN_FIELDS) >= threshold
            }
            for gap in (2, 3):
                episodes = clusters(wet, observed, gap)
                event_results[
                    f"max_station_ge_{threshold}mm_drygap_{gap}days"
                ] = [
                    {
                        "start": group[0],
                        "end": group[-1],
                        "wet_days": len(group),
                        "joined_target_days": sum(
                            d in joined_targets for d in group
                        ),
                    }
                    for group in episodes
                ]
        report = {
            "schema_version": "sh-v2-inventory-v1",
            "snapshot_at": now,
            "read_only": True,
            "scope": "local PostgreSQL, songhinh; one forecast point only; not multi-point dataset readiness or Orange Pi",
            "forecast_location_code": options["location_code"],
            "issue_timezone": str(VN),
            "issue_rule": "07:30 D -> daily mean Qve D+1; observations D-1",
            "source_counts": {
                "hydrology": len(hydro),
                "production": len(production),
                "daily_rain": len(rain),
                "forecast_revisions": len(revisions),
                "forecast_fetches": len(fetches),
                "successful_fetches": len(successes),
                "vrain_raw_samples": len(samples),
                "verified_or_unverified_intervals": intervals,
            },
            "locations": locations,
            "forecast_history": [
                {
                    "id": r["id"],
                    "received_at": r["received_at"],
                    "source_issued_at": r["source_issued_at"],
                    "daily_dates": [
                        d["date"] for d in r["data"].get("daily", [])
                    ],
                    "hourly_rows": len(r["data"].get("hourly", [])),
                }
                for r in revisions
            ],
            "fetch_history": [
                {
                    k: f[k]
                    for k in (
                        "id",
                        "started_at",
                        "finished_at",
                        "status",
                        "revision_id",
                        "error_code",
                    )
                }
                for f in fetches
            ],
            "archive": {
                "first_received": min(
                    (r["received_at"] for r in revisions), default=None
                ),
                "last_received": max(
                    (r["received_at"] for r in revisions), default=None
                ),
                "last_success": max(
                    (f["finished_at"] for f in successes), default=None
                ),
                "fetch_statuses": dict(Counter(f["status"] for f in fetches)),
                "provider_issue_times_present": sum(
                    r["source_issued_at"] is not None for r in revisions
                ),
                "raw_first": min(
                    (s["source_timestamp"] for s in samples), default=None
                ),
                "raw_last": max(
                    (s["source_timestamp"] for s in samples), default=None
                ),
            },
            "counts": {
                key: sum(bool(r[key]) for r in issues)
                for key in (
                    "forecast_usable",
                    "label_valid",
                    "past_qve_valid",
                    "qcm_valid",
                    "rain_six_fields_valid",
                    "past_qve_current_version_known_asof",
                    "joinable_under_daily_availability_assumption",
                )
            },
            "missing_forecast_reason_counts": dict(
                Counter(
                    reason for r in issues for reason in r["forecast_reasons"]
                )
            ),
            "rain_statuses": dict(Counter(r["sync_status"] for r in rain)),
            "rain_observed_numeric_days": len(observed),
            "candidate_events": event_results,
            "confirmed_independent_rain_events": None,
            "notes": [
                "Candidate events use any of six daily stations, NOT basin mean.",
                "Legacy zero values and unknown daily status cannot confirm dry gaps.",
                "No source-issued time is fabricated; fetch time is not model issue time.",
                "Current updated_at after issue means historical version is unknown, not necessarily absent.",
                "Daily observation availability at 07:30 remains an assumption, not approval proof.",
                "D remaining rainfall requires explicit treatment of the overlapping 07:00-08:00 bin.",
                "Candidate clusters are not verified independent meteorological/hydrological events.",
            ],
            "issues": issues,
        }
        with Path(options["output"]).open("x", encoding="utf-8") as handle:
            json.dump(
                report,
                handle,
                default=str,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
        self.stdout.write(json.dumps(report["counts"]))
