"""Fixed offline October–March A/B comparison; no model deployment or winner selection."""
import argparse
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

try:
    from .train import build_dataset, before_fit, columns, matrix, metrics, dump
except ImportError:
    from train import build_dataset, before_fit, columns, matrix, metrics, dump
from thongsothuyvan.inflow_seasons import season_key, season_bounds, event_scores


def split_season(rows, year, seasonal_only=False):
    start, end = season_bounds(year)
    test = sorted([r for r in rows if str(start) <= r["target_day"] < str(end)],
                  key=lambda r: r["target_day"])
    if not test:
        raise ValueError(f"No evaluation rows for season {year}")
    # Freeze once before the first issue; no fitting to later labels in this season.
    cutoff = datetime.fromisoformat(test[0]["issue_time"])
    train = before_fit([r for r in rows if r["target_day"] < str(start)], cutoff)
    if seasonal_only:
        train = [r for r in train if season_key(r["target_day"]) is not None]
    return train, test, cutoff


def score(rows, predictions):
    if len(rows) != len(predictions):
        raise ValueError("Prediction count must match targets")
    y = [r["target_qve"] for r in rows]
    paired = [{"target_day": r["target_day"], "actual": r["target_qve"], "prediction": float(p)}
              for r, p in zip(rows, predictions)]
    by_day = {r["target_day"]: r for r in paired}
    phases = {"rising": [], "falling": [], "steady": []}
    for row in paired:
        previous = by_day.get(str(date.fromisoformat(row["target_day"]) - timedelta(days=1)))
        if previous is not None:
            change = row["actual"] - previous["actual"]
            phases["rising" if change > 0 else "falling" if change < 0 else "steady"].append(row)
    return {"metrics": metrics(y, predictions), "events": event_scores(paired),
            "actual_phase_metrics_retrospective": {
                key: metrics([r["actual"] for r in values], [r["prediction"] for r in values])
                for key, values in phases.items()},
            "high_day_detection_research_threshold_300": {
                "missed": sum(r["actual"] > 300 and r["prediction"] <= 300 for r in paired),
                "hit": sum(r["actual"] > 300 and r["prediction"] > 300 for r in paired),
                "false_alarm": sum(r["actual"] <= 300 and r["prediction"] > 300 for r in paired)}}


def experiment(source, lag):
    if source.get("schema_version") != "sh-production-source-v2" or source.get("qve_source") != "ThongsoSanxuat.cot_i":
        raise ValueError("Production source snapshot required")
    rows, metadata = build_dataset(source, lag)
    results, predictions = [], []
    # Fixed before evaluation: no hyperparameter search on these results.
    for year in (2022, 2023, 2024, 2025, 2026):
        train, test, cutoff = split_season(rows, year)
        if len(train) < 100:
            raise ValueError("Insufficient training history")
        start, end = season_bounds(year)
        season = {"season": f"{year}-{year+1}", "fit_cutoff": cutoff.isoformat(),
            "first_target": test[0]["target_day"], "last_target": test[-1]["target_day"],
            "calendar_days": (end-start).days, "evaluated_days": len(test),
            "full_calendar_coverage": len(test) == (end-start).days,
            "role": "development_comparison" if year <= 2024 else "previously_exposed_exploratory",
            "models": {}}
        preds = {"B0": [r["baseline_persistence"] for r in test],
                 "mean3": [r["baseline_mean3"] for r in test]}
        for mode in ("A_all_year", "B_oct_mar"):
            fit_rows, same_test, _ = split_season(rows, year, mode == "B_oct_mar")
            assert [r["target_day"] for r in same_test] == [r["target_day"] for r in test]
            if len(fit_rows) < 100:
                raise ValueError("Insufficient seasonal training history")
            for group in ("qve", "rain_no_alias"):
                names = columns(fit_rows, group)
                x, xt = matrix(fit_rows, names), matrix(test, names)
                y = np.array([r["target_qve"] for r in fit_rows])
                models = {
                    "ridge": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                            StandardScaler(), Ridge(alpha=1000)),
                    "small_tree": HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=7,
                        min_samples_leaf=30, learning_rate=0.05, l2_regularization=10,
                        early_stopping=False, random_state=42),
                }
                for kind, model in models.items():
                    key = f"{mode}_{group}_{kind}"
                    model.fit(x, y)
                    preds[key] = np.maximum(0, model.predict(xt)).tolist()
                    season["models"][key] = {"train_n": len(fit_rows), "features": names}
        for key, values in preds.items():
            season["models"].setdefault(key, {}).update(score(test, values))
        results.append(season)
        predictions.extend({"season": season["season"], "day": row["target_day"],
            "actual": row["target_qve"], **{key: float(values[i]) for key, values in preds.items()}}
            for i, row in enumerate(test))
    return {"protocol": __doc__, "lag_days": lag, "dataset": metadata, "seasons": results,
        "production_ready": False, "limitations": [
            "October–March is a user-defined priority window, not a regional climate assertion.",
            "2026 has been examined previously; no blind test or production winner declared.",
            "Historical rainfall windows and receipt times remain unverified; lag is an assumption.",
            "Rain variant includes Qcm and excludes ambiguous Xa_Ea_M_doan; not a pure rain ablation.",
            "No Open-Meteo features: the available export is dated November 13, not current live data.",
            "Daily-average Qve, not instantaneous flood peaks; 300 is a research-only threshold.",
            "Missing days are excluded, not filled with zero; report coverage for every season."]}, predictions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--lag-days", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Output must be a new directory")
    raw = args.source.read_bytes()
    report, predictions = experiment(json.loads(raw), args.lag_days)
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    args.output.mkdir(parents=True)
    dump(args.output / "report.json", report)
    dump(args.output / "predictions.json", predictions)
    print(json.dumps([{ "season": s["season"], "n": s["evaluated_days"],
        "mae": {k: v["metrics"]["mae"] for k,v in s["models"].items()}}
        for s in report["seasons"]], indent=2))
