"""Exploratory residual Ridge; never deploys or updates production forecasts.

Protocol fixed before this run: rolling validation 2023/24/25, select weighted
MAE on those folds only. 2026 is already exposed and is descriptive, not blind.
"""
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

try:
    from .train import matrix, columns, before_fit, metrics, build_dataset, dump
except ImportError:
    from train import matrix, columns, before_fit, metrics, build_dataset, dump
from thongsothuyvan.inflow_forecasting import prepare_sources, number, RAIN_FIELDS, VN


def fit_delta(rows, names, alpha):
    x = matrix(rows, names)
    medians = np.array([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0 for c in x.T])
    filled = np.where(np.isfinite(x), x, medians)
    scaler = StandardScaler().fit(filled)
    y = np.array([r["target_qve"] - r["baseline_persistence"] for r in rows])
    ridge = Ridge(alpha=alpha).fit(scaler.transform(filled), y)
    return medians, scaler, ridge, names


def predict_delta(model, rows):
    medians, scaler, ridge, names = model
    x = matrix(rows, names)
    delta = ridge.predict(scaler.transform(np.where(np.isfinite(x), x, medians)))
    # Preserve negative corrections. Clip only the final physical flow estimate.
    return np.maximum(0, np.array([r["baseline_persistence"] for r in rows]) + delta).tolist()


def rolling_folds(rows):
    folds = []
    for year in (2023, 2024, 2025):
        validation = [r for r in rows if r["target_day"].startswith(str(year))]
        # First next-year target is issued Dec 31: exclude labels not known then.
        validation = before_fit(validation, datetime(year, 12, 31, 7, 30, tzinfo=VN))
        if not validation:
            raise ValueError(f"Missing development validation year {year}")
        train = before_fit([r for r in rows if r["target_day"] < f"{year}-01-01"],
                           datetime.fromisoformat(validation[0]["issue_time"]))
        if min(len(train), len(validation)) < 30:
            raise ValueError("Insufficient rolling fold")
        folds.append((year, train, validation))
    return folds


def select_delta(rows):
    folds = rolling_folds(rows)
    search = []
    for group in ("qve", "rain_no_alias"):
        for alpha in (1., 100., 1000.):
            actual, predicted, details = [], [], []
            for year, train, validation in folds:
                model = fit_delta(train, columns(train, group), alpha)
                predictions = predict_delta(model, validation)
                y = [r["target_qve"] for r in validation]
                actual.extend(y)
                predicted.extend(predictions)
                details.append({"year": year, "train_n": len(train),
                                "metrics": metrics(y, predictions)})
            search.append({"group": group, "alpha": alpha,
                           "metrics": metrics(actual, predicted), "folds": details})
    search.sort(key=lambda r: (r["metrics"]["mae"], r["group"], r["alpha"]))
    return search[0], search


def grouped_scores(rows, predictions):
    groups = {}
    for row, prediction in zip(rows, predictions):
        month = int(row["target_day"][5:7])
        flow = row["target_qve"]
        # Calendar quarters, not an assumed local hydrological wet/dry season.
        labels = [f"quarter_{(month-1)//3+1}",
                  "qve_0_30" if flow <= 30 else "qve_30_100" if flow <= 100
                  else "qve_100_300" if flow <= 300 else "qve_gt300"]
        for label in labels:
            groups.setdefault(label, ([], []))[0].append(flow)
            groups[label][1].append(prediction)
    return {k: metrics(*v) for k, v in groups.items()}


def quality_audit(source):
    hydro, production, rain, duplicates = prepare_sources(source)
    values = [(day, r) for day, r in hydro.items() if number(r.get("qve")) is not None]
    if not hydro:
        raise ValueError("No production rows")
    start, end = min(hydro), max(hydro)
    missing = []
    missing_rain = []
    current = start
    while current <= end:
        if current not in hydro:
            missing.append(str(current))
        if current not in rain:
            missing_rain.append(str(current))
        current += timedelta(days=1)
    return {"date_range": [str(start), str(end)], "duplicate_days": duplicates,
            "missing_or_duplicate_qve_days": missing,
            "missing_or_duplicate_rain_days": missing_rain,
            "invalid_qve_days": [str(d) for d, r in hydro.items() if number(r.get("qve")) is None],
            "largest_qve_for_review_not_automatic_errors": [
                {"day": str(d), "id": r["id"], "qve": r["qve"]}
                for d, r in sorted(values, key=lambda v: v[1]["qve"], reverse=True)[:20]],
            "rain_sync_status": dict(Counter(r.get("sync_status") or "unknown" for r in rain.values())),
            "rain_fields": {field: {
                "zero": sum(number(r.get(field)) == 0 for r in rain.values()),
                "missing_or_invalid": sum(number(r.get(field)) is None for r in rain.values())
            } for field in RAIN_FIELDS},
            "invalid_qcm_rows": sum(number(r.get("cot_j")) is None for r in production.values()),
            "historical_asof_verified": False,
            "zero_rain_means": "observed_no_rain_as_confirmed_by_data_owner",
            "historical_rain_window_and_receipt_times_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--lag-days", type=int, choices=[1, 2], default=1)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    source = json.loads(raw)
    if source.get("schema_version") != "sh-production-source-v2":
        raise ValueError("Production snapshot required")
    audit = quality_audit(source)
    rows, meta = build_dataset(source, args.lag_days)
    selected, search = select_delta(rows)
    test = [r for r in rows if r["target_day"] >= "2026-01-01"]
    if not test:
        raise ValueError("No exploratory test dates")
    development = before_fit([r for r in rows if r["target_day"] < "2026-01-01"],
                             datetime.fromisoformat(test[0]["issue_time"]))
    model = fit_delta(development, columns(development, selected["group"]), selected["alpha"])
    predictions = {"B0": [r["baseline_persistence"] for r in test],
                   "B1": [r["baseline_mean3"] for r in test],
                   "delta_Ridge": predict_delta(model, test)}
    y = [r["target_qve"] for r in test]
    report = {"protocol": __doc__, "source_sha256": hashlib.sha256(raw).hexdigest(),
              "lag_days": args.lag_days, "dataset": meta, "quality_audit": audit,
              "selected_on_development_only": selected, "search": search,
              "development_range": [development[0]["target_day"], development[-1]["target_day"]],
              "exploratory_test_range": [test[0]["target_day"], test[-1]["target_day"]],
              "test": {k: metrics(y, p) for k, p in predictions.items()},
              "groups": {k: grouped_scores(test, p) for k, p in predictions.items()},
              "production_ready": False,
              "limitations": ["2026 already exposed; no independent final skill claim.",
                              "Observed zero means no rain; missing values remain missing. Historical rain windows and receipt times are unverified.",
                              "Availability is assumed, not reconstructed from revision history.",
                              "No archived weather forecasts or operational controls used."]}
    args.output.mkdir(parents=True, exist_ok=False)
    dump(args.output / "report.json", report)
    dump(args.output / "predictions.json", [
        {"day": r["target_day"], "actual": r["target_qve"],
         **{k: p[i] for k, p in predictions.items()}} for i, r in enumerate(test)])
    print(json.dumps({"selected": {k: selected[k] for k in ("group", "alpha")},
                      "test": report["test"], "production_ready": False}, indent=2))


if __name__ == "__main__":
    main()
