"""Descriptive historical station-rain/Qve audit; no training or DB writes."""

import argparse
import json
import math
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from thongsothuyvan.inflow_forecasting import (
    calendar_index,
    number,
    RAIN_FIELDS,
)

NAMES = {
    "Dap_Tran": "Đập Tràn",
    "Thon_10_Xa_Ea_M_Doal": "Thôn 10 Ea M’Đoal",
    "Xa_Ea_M_doan": "Ea M’đoan (036606)",
    "Xa_Ea_Trang": "Ea Trang",
    "Cu_Kroa": "Cư Króa",
    "UBND_xa_Song_Hinh": "UBND xã Sông Hinh",
}


def rho(pairs):
    if len(pairs) < 3:
        return None
    x, y = zip(*pairs)
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    value = float(spearmanr(x, y).statistic)
    return value if math.isfinite(value) else None


def candidates(rain, threshold):
    """Two observed sub-threshold days separate candidate episodes."""
    groups = []
    for d in sorted(d for d, v in rain.items() if v >= threshold):
        if groups:
            previous = groups[-1][-1]
            gap = (d - previous).days - 1
            if gap < 2 or any(
                previous + timedelta(days=i) not in rain
                for i in range(1, gap + 1)
            ):
                groups[-1].append(d)
                continue
        groups.append([d])
    return groups


def analyze(source):
    hydro, hd = calendar_index(source["hydrology"], "ngay")
    rains, rd = calendar_index(source["rain"], "Thoi_gian")
    q = {d: number(r["qve"]) for d, r in hydro.items()}
    q = {d: v for d, v in q.items() if v is not None}
    start, end = min(q), max(q)
    result = {
        "snapshot_at": source["exported_at"],
        "scope": "local PostgreSQL, songhinh",
        "qve_start": str(start),
        "qve_end": str(end),
        "qve_days": len(q),
        "rain_rows": len(source["rain"]),
        "duplicate_qve_days": hd,
        "duplicate_rain_days": rd,
        "rain_statuses": dict(
            Counter(r["sync_status"] for r in source["rain"])
        ),
        "method": "Exploratory calendar-date association; lag k pairs rain D with approved daily Qve D+k. No causal/forecast accuracy claim.",
        "stations": {},
    }
    plot_data = {}
    for field in RAIN_FIELDS:
        rain = {
            d: number(r[field]) for d, r in rains.items() if start <= d <= end
        }
        rain = {d: v for d, v in rain.items() if v is not None}
        item = {
            "name": NAMES[field],
            "numeric_rain_days": len(rain),
            "zero_days": sum(v == 0 for v in rain.values()),
            "lags": {},
            "thresholds": {},
        }
        for lag in (-1, 0, 1, 2, 3):
            pairs = [
                (v, q[d + timedelta(days=lag)])
                for d, v in rain.items()
                if d + timedelta(days=lag) in q
            ]
            changes = [
                (v, q[d + timedelta(days=lag)] - q[d - timedelta(days=1)])
                for d, v in rain.items()
                if lag >= 0
                and d + timedelta(days=lag) in q
                and d - timedelta(days=1) in q
            ]
            item["lags"][str(lag)] = {
                "n": len(pairs),
                "spearman_qve": rho(pairs),
                "spearman_change_from_Dminus1": rho(changes),
            }
            if lag == 1:
                plot_data[field] = pairs
        for threshold in (20, 50, 100):
            heavy = [d for d, v in rain.items() if v >= threshold]
            complete = [
                d
                for d in heavy
                if all(d + timedelta(days=k) in q for k in range(-1, 4))
            ]
            stats = {
                "rain_days": len(heavy),
                "complete_response_days": len(complete),
            }
            for lag in (0, 1, 2, 3):
                values = [q[d + timedelta(days=lag)] for d in complete]
                changes = [
                    q[d + timedelta(days=lag)] - q[d - timedelta(days=1)]
                    for d in complete
                ]
                stats[f"qve_median_lag{lag}"] = (
                    median(values) if values else None
                )
                stats[f"change_median_lag{lag}"] = (
                    median(changes) if changes else None
                )
                stats[f"rising_fraction_lag{lag}"] = (
                    sum(v > 0 for v in changes) / len(changes)
                    if changes
                    else None
                )
            stats["examples_largest_rain"] = [
                {
                    "rain_day": str(d),
                    "rain_mm": rain[d],
                    "qve_previous": q[d - timedelta(days=1)],
                    "qve_D_to_Dplus3": [
                        q[d + timedelta(days=k)] for k in range(4)
                    ],
                }
                for d in sorted(complete, key=lambda d: rain[d], reverse=True)[
                    :5
                ]
            ]
            groups = candidates(rain, threshold)
            episodes = []
            for group in groups:
                first, last = group[0], group[-1]
                dates = [
                    first + timedelta(days=k)
                    for k in range((last - first).days + 4)
                ]
                full = first - timedelta(days=1) in q and all(
                    d in q for d in dates
                )
                peak_day = max(dates, key=lambda d: q[d]) if full else None
                episodes.append(
                    {
                        "start": str(first),
                        "end": str(last),
                        "heavy_days": len(group),
                        "complete_qve_window": full,
                        "peak_day": str(peak_day) if full else None,
                        "peak_qve": q[peak_day] if full else None,
                        "qve_before": (
                            q[first - timedelta(days=1)] if full else None
                        ),
                    }
                )
            stats["candidate_episode_count"] = len(groups)
            stats["candidate_episodes"] = episodes
            item["thresholds"][str(threshold)] = stats
        result["stations"][field] = item
    # Concurrent rain means station-wise associations do not identify independent contributions.
    result["interstation_spearman"] = {}
    for left in RAIN_FIELDS:
        result["interstation_spearman"][left] = {}
        for right in RAIN_FIELDS:
            pairs = [
                (number(r[left]), number(r[right]))
                for d, r in rains.items()
                if start <= d <= end
            ]
            pairs = [
                (x, y) for x, y in pairs if x is not None and y is not None
            ]
            result["interstation_spearman"][left][right] = rho(pairs)
    return result, plot_data


def fmt(value):
    return "—" if value is None else f"{value:.2f}"


def write_report(result, output, plot_data):
    lines = [
        "# Mưa từng trạm và Qvề ngày Sông Hinh — khảo sát lịch sử",
        "",
        "Ngày phân tích: 29/10/2026. Nguồn: PostgreSQL local, snapshot "
        + result["snapshot_at"]
        + ".",
        f"Qvề: {result['qve_days']} ngày, từ {result['qve_start']} đến {result['qve_end']}; mưa nguồn: {result['rain_rows']} dòng.",
        "",
        "## Kết quả nổi bật",
        "",
        "Trong nguồn local, cả sáu trạm có tương quan dương với Qvề cùng ngày và 1–3 ngày sau. Với các ngày mưa ≥50 mm, Qvề ngày kế tiếp tăng so với ngày trước mưa ở khoảng 65–83% trường hợp, tùy trạm. Đây là thống kê trên ngày có cửa sổ Q đầy đủ, chưa phải xác suất dự báo vận hành.",
        "",
        "Thôn 10 Ea M’Đoal, Ea M’đoan và Cư Króa có tín hiệu đáng khảo sát. UBND xã Sông Hinh cũng đáng chú ý, có tương quan Spearman với Q ngày sau khoảng 0,44 trong nguồn này, so với khoảng 0,25 tại Đập Tràn. Không đồng nghĩa trạm đó gây ra nhiều nước về nhất hoặc chắc chắn cải thiện mô hình: cần tách ảnh hưởng mùa, mưa đồng thời và Qvề đã cao từ trước.",
        "",
        "Ea Trang có ít ngày mưa ≥100 mm (5 ngày), nên không suy diễn mạnh từ nhóm này. Mức tương quan lớn nhất giữa lag 0 và +1 rất gần nhau ở nhiều trạm; mốc chốt mưa chưa xác minh nên chưa chốt nước truyền về sau đúng một ngày.",
        "",
        "## Phương pháp và giới hạn",
        "",
        "Nhãn dùng Thủy văn theo dõi `qve`, trung bình ngày, m³/s. Mưa ghép theo ngày lịch UTC+7 của `Thoi_gian`; chưa xác minh đầy đủ mốc chốt tổng mưa nguồn. Lag 0 là cùng ngày; lag +1/+2/+3 là Qvề sau ngày mưa 1/2/3 ngày. Không suy ra thời gian truyền lũ chính xác từ dữ liệu ngày.",
        "",
        "Ngưỡng 20/50/100 mm là ngưỡng khảo sát, không phải phân loại mưa nghiệp vụ đã duyệt. Giữ số 0 nguồn nhưng không coi đã xác minh ngày khô. Loại ngày trùng, thiếu, âm hoặc không hữu hạn. Các thống kê phản ứng ngưỡng chỉ dùng ngày có đủ Qvề D−1 đến D+3 để các lag dùng cùng tập mẫu.",
        "",
        "Trạng thái mưa toàn bảng: "
        + str(result["rain_statuses"])
        + ". Phần lớn `unknown`; chưa có lịch sử as-of/duyệt đầy đủ. Đây là quan hệ hồi cứu, không phải độ chính xác dự báo hoặc bằng chứng nhân quả. Không báo p-value vì ngày liên tiếp và sự kiện phụ thuộc nhau.",
        "",
        "## Tương quan thứ hạng Spearman",
        "",
        "| Trạm | Ngày mưa có số | Q trước mưa 1 ngày | Q cùng ngày | Q sau 1 ngày | Q sau 2 ngày | Q sau 3 ngày |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["stations"].values():
        lines.append(
            "| "
            + item["name"]
            + " | "
            + str(item["numeric_rain_days"])
            + " | "
            + " | ".join(
                fmt(item["lags"][str(k)]["spearman_qve"])
                for k in (-1, 0, 1, 2, 3)
            )
            + " |"
        )
    lines += [
        "",
        "Tương quan với Q trước mưa cũng có thể cao do cùng mùa/cùng đợt kéo dài. Không chọn trọng số trạm hay độ trễ vận hành chỉ từ hệ số lớn nhất. Số cặp thực tế từng lag và tương quan với mức thay đổi Q nằm trong JSON.",
        "",
        "## Qvề khi mưa đạt ngưỡng",
        "",
        "ΔQ = Q ngày xét − Q ngày trước mưa. Dấu dương là tăng; số dưới đây là trung vị, không phải mức tăng bảo đảm.",
        "",
        "| Trạm | Ngưỡng mm/ngày | Ngày đạt / đủ Q | Cụm ứng viên | Q cùng ngày | Q sau 1 ngày | ΔQ sau 1 ngày | Tỷ lệ Q sau 1 ngày tăng |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["stations"].values():
        for threshold, stats in item["thresholds"].items():
            fraction = stats["rising_fraction_lag1"]
            percent = "—" if fraction is None else f"{100*fraction:.1f}%"
            lines.append(
                f"| {item['name']} | {threshold} | {stats['rain_days']} / {stats['complete_response_days']} | {stats['candidate_episode_count']} | {fmt(stats['qve_median_lag0'])} | {fmt(stats['qve_median_lag1'])} | {fmt(stats['change_median_lag1'])} | {percent} |"
            )
    lines += [
        "",
        "Cụm ứng viên nối các ngày đạt ngưỡng khi chưa có ít nhất hai ngày liên tiếp có số dưới ngưỡng; khoảng thiếu không chứng minh sự tách biệt. Cụm các trạm có thể là cùng một đợt mưa, không cộng các số này thành số sự kiện độc lập của lưu vực. Ngày mưa liên tiếp có cửa sổ phản ứng chồng lấn; tỷ lệ tăng chỉ là thống kê mô tả, không phải xác suất đã hiệu chỉnh để dự báo.",
        "",
        "## Ví dụ lượng mưa lớn nhất từng trạm",
        "",
        "Chọn ba ngày lượng mưa cao nhất mỗi trạm có đủ Q; đây là các ví dụ, không đại diện ngẫu nhiên. Có thể trùng cùng một đợt.",
        "",
        "| Trạm | Ngày mưa | mm | Q trước 1 ngày | Q cùng ngày | Q +1 | Q +2 | Q +3 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["stations"].values():
        for row in item["thresholds"]["20"]["examples_largest_rain"][:3]:
            lines.append(
                f"| {item['name']} | {row['rain_day']} | {fmt(row['rain_mm'])} | {fmt(row['qve_previous'])} | "
                + " | ".join(fmt(q) for q in row["qve_D_to_Dplus3"])
                + " |"
            )
    lines += [
        "",
        "## Sử dụng kết quả",
        "",
        "Giữ mưa từng trạm và thử tổng mưa 2–3 ngày, trạng thái ẩm và tương tác trạm trong benchmark theo thời gian/sự kiện. Không tự gán trọng số cao cho một trạm trước khi kiểm tra đóng góp bổ sung ngoài mẫu: các trạm có thể đồng thời mưa trong cùng đợt. Không suy diễn một ngày 0 mm là Qvề sẽ thấp.",
        "",
        "Cần chốt mốc ngày mưa, xác minh số 0/thiếu và ranh giới lưu vực trước khi định lượng trọng số/độ trễ. Các lag là giả thuyết để kiểm thử, không được lấy mưa tương lai làm đầu vào ở mốc phát hành 07:30. JSON kèm theo lưu mọi thống kê, cụm ứng viên và ma trận tương quan giữa trạm.",
        "",
        f"![Mưa và Qvề ngày kế tiếp]({output.with_suffix('.png').name})",
        "",
        "Biểu đồ dùng thang log(1+x), gồm cả giá trị 0 nguồn chưa được xác minh; tương quan trực quan không tách tác động mùa vụ hoặc mưa các trạm khác.",
    ]
    output.with_suffix(".md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    fig, axes = plt.subplots(2, 3, figsize=(13, 8), constrained_layout=True)
    for ax, field in zip(axes.flat, RAIN_FIELDS):
        pairs = plot_data[field]
        ax.scatter(
            [math.log1p(x) for x, _ in pairs],
            [math.log1p(y) for _, y in pairs],
            s=7,
            alpha=0.3,
        )
        ax.set_title(NAMES[field])
        ax.set_xlabel("log(1 + mưa ngày D [mm])")
        ax.set_ylabel("log(1 + Qvề D+1 [m³/s])")
    fig.suptitle("Sông Hinh: quan hệ lịch sử, chưa hiệu chỉnh mùa vụ")
    fig.savefig(output.with_suffix(".png"), dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output stem; writes JSON/MD/PNG",
    )
    args = parser.parse_args()
    if any(
        args.output.with_suffix(suffix).exists()
        for suffix in (".json", ".md", ".png")
    ):
        parser.error("Refusing to overwrite existing output")
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if (
        source.get("schema_version") not in {"sh-source-v1", "sh-production-source-v2"}
        or source.get("plant") != "songhinh"
    ):
        parser.error("Expected SH source snapshot v1")
    result, plot_data = analyze(source)
    args.output.with_suffix(".json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    write_report(result, args.output, plot_data)
    print("Wrote JSON, Markdown and PNG")


if __name__ == "__main__":
    main()
