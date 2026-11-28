# B0 diagnostics and next offline experiment

## Scope

No change to publication, reconciliation, schedules, production DB or model selection.
`report_inflow_b0_sh` keeps existing fields and adds `diagnostics`:
publication groups (07:30–07:45 Vietnam is the existing grace window), source age
relative to issue day, MAE/RMSE/bias/max error, worst five days, top-three share of
absolute error and dated series for plotting. Only latest verified evaluations
are scored. Groups have different dates and are not causal comparisons.

## Orange Pi: read-only collection

Run after pulling the reviewed code (do not paste Windows commands into SSH):

```bash
cd /var/www/backend/phan-mem-quan-ly-cv
sudo docker compose -f docker-compose.prod.yml exec -T app python manage.py report_inflow_b0_sh
sudo docker compose -f docker-compose.prod.yml exec -T app python manage.py export_inflow_sh --output /tmp/sh-production-20261113.json
sudo docker cp vsh-prod-app-1:/tmp/sh-production-20261113.json /home/orangepi/sh-production-20261113.json
sudo chown orangepi:orangepi /home/orangepi/sh-production-20261113.json
chmod 600 /home/orangepi/sh-production-20261113.json
sha256sum /home/orangepi/sh-production-20261113.json
```

Use a NEW dated filename on subsequent exports. Export refuses overwrite and uses
a PostgreSQL repeatable-read, read-only transaction. Files contain business data;
never commit them. Export is not a backup of the whole application.

## Windows PowerShell: freeze and audit

```powershell
cd E:\SangKien\phan-mem-quan-ly-cv
scp orangepi@192.168.1.133:/home/orangepi/sh-production-20261113.json research/inflow_sh/runs/sh-production-20261113.json
Get-FileHash research/inflow_sh/runs/sh-production-20261113.json -Algorithm SHA256
.venv-inflow/Scripts/python research/inflow_sh/audit_snapshot.py --source research/inflow_sh/runs/sh-production-20261113.json --start 2026-11-08 --end 2026-11-12 --output research/inflow_sh/runs/event-audit-20261113.json
```

Compare hashes. Inspect missing/duplicate/invalid days, raw Qve and level, and
creation/update times. Numerically valid extremes MUST still be checked against
the original production records, rainfall, turbine flow and spill observations.
The snapshot audit does not infer that high flow is an error, does not fill gaps,
and does not prove historical availability before 07:30. Use the existing
`audit_inflow_v2_sh --output /tmp/<new-name>.json` for rain/NWP availability inventory;
its default location covers one forecast point, not all SH points.

## Offline benchmark (after source review)

```powershell
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
.venv-inflow/Scripts/python research/inflow_sh/train.py --source research/inflow_sh/runs/sh-production-20261113.json --output research/inflow_sh/runs/production-20261113-lag1 --lag-days 1 --event-checks
.venv-inflow/Scripts/python research/inflow_sh/train.py --source research/inflow_sh/runs/sh-production-20261113.json --output research/inflow_sh/runs/production-20261113-lag2 --lag-days 2
```

New output directories only. Existing pipeline compares B0/B1/Ridge with
chronological splits and train-only preprocessing. 2026 results have already been
seen: this rerun is EXPLORATORY, not an independent final validation. Do not tune
on the November event and call it a blind test. Freeze candidate and thresholds
before a new future shadow period. No artifact is promoted automatically.

## Verification and remaining work

Pure tests cover source age/time zone, late publication, excluded unfinished days,
error metrics, empty results, zero/missing/duplicate source values and legacy rejection.
Local snapshots inspected on 2026-11-13 were `sh-source-v1`; Docker had no running
local application/database. A fresh production snapshot is required before a new
data audit or benchmark can be claimed. No live retraining result is reported.
Rain-aware model, scheduled candidate shadow publication, plots and independent
hydrological verification remain subsequent work, not completed features.
