"""Render the frozen v1 results without fitting or selecting new models."""

import argparse
import json
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--sensitivity", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    r = json.loads((args.run / "report.json").read_text(encoding="utf-8"))
    m = json.loads((args.run / "manifest.json").read_text(encoding="utf-8"))
    s = json.loads(
        (args.sensitivity / "report.json").read_text(encoding="utf-8")
    )
    predictions = pd.read_csv(
        args.run / "test_predictions.csv", parse_dates=["target_day"]
    )
    fig, axes = plt.subplots(2, 1, figsize=(13, 8), constrained_layout=True)
    for col, label in [
        ("actual_qve", "Observed daily Qve"),
        ("B0", "B0 persistence"),
        ("Ridge", "Ridge (unqualified)"),
    ]:
        axes[0].plot(
            predictions.target_day,
            predictions[col],
            label=label,
            linewidth=1.2,
        )
    axes[0].set(
        ylabel="m3/s",
        title="2026 partial-year holdout: retrospective SH experiment",
    )
    axes[0].legend()
    folds = r["events_development"]["folds"]
    x = list(range(1, len(folds) + 1))
    axes[1].plot(
        x,
        [f["baseline"]["mae"] for f in folds],
        "o-",
        label="Preselected baseline",
    )
    axes[1].plot(
        x, [f["ridge"]["mae"] for f in folds], "o-", label="Nested Ridge"
    )
    axes[1].set(
        xlabel="Candidate event fold",
        ylabel="Event MAE (m3/s)",
        title="Retrospective LOFEO (not operational backtest)",
    )
    axes[1].legend()
    chart = args.run / "evaluation.png"
    fig.savefig(chart, dpi=150)
    plt.close(fig)
    table = "\n".join(
        f"| {name} | {v['mae']:.3f} | {v['rmse']:.3f} | {v['nse']:.3f} | {v['bias']:.3f} |"
        for name, v in r["test_2026"].items()
    )
    source = json.loads(
        (args.run.parent / "source-v1.json").read_text(encoding="utf-8")
    )
    text = f"""# Kết quả thử nghiệm Qvề Sông Hinh v1 — chưa đạt triển khai chính thức

Ngày: 26/10/2026. Đây là kết quả **hồi cứu (hindcast)**, không phải độ chính xác của một hệ thống đã phát hành dự báo trong quá khứ.

## Dữ liệu và giao thức

Snapshot chỉ đọc có {len(source['hydrology'])} dòng Qvề thủy văn, {len(source['production'])} dòng sản xuất để lấy Qcm và {len(source['rain'])} ngày mưa. Dataset có {m['rows']} lần phát hành hợp lệ theo chính sách. Không yêu cầu mọi đặc trưng mưa đều đủ; ô thiếu được giữ và điền từ tập huấn luyện kèm cờ thiếu. Dữ liệu gốc không thay đổi. Mô hình chọn nhóm `{r['selected']['group']}`, alpha={r['selected']['alpha']} bằng tập xác thực (validation), không bằng tập kiểm tra (test).

Phát hành 07:30 ngày D, đích là Qvề trung bình ngày D+1. Giả định dữ liệu ngày D−1 đã có lúc 07:00 ngày D. Chưa tái lập được giờ duyệt/nhận thực tế trong lịch sử. Nhãn Qvề dùng Thủy văn theo dõi; Qcm dùng Thông số sản xuất. Chưa có lịch sử dự báo khí tượng NWP để đưa vào huấn luyện.

Huấn luyện: 2023–2024, {r['split_counts']['train']} mẫu sau khi loại nhãn chưa sẵn có. Xác thực: 2025, {r['split_counts']['validation']} mẫu; 20 cấu hình Ridge thuộc bốn nhóm đặc trưng. Huấn luyện lại trước test: {r['split_counts']['final_fit_development']} mẫu có nhãn đã sẵn có theo giả định trước lần phát hành test đầu tiên. Test: {r['split_counts']['test']} ngày đích trong năm 2026. Trung vị điền thiếu và tham số chuẩn hóa chỉ được fit trên tập huấn luyện của từng lượt.

## Kết quả kiểm tra năm 2026

| Mô hình | MAE (m³/s) | RMSE (m³/s) | NSE | Bias (m³/s) |
|---|---:|---:|---:|---:|
{table}

Baseline được chọn trước khi xem test là **{r['best_baseline_selected_on_validation']}**. B1 có điểm test tốt hơn B0 không phải lý do đổi baseline sau khi xem kết quả. Ridge không đạt mục tiêu giảm MAE 10%; mức cải thiện so với baseline đã chọn là {r['test_mae_improvement_vs_preselected_baseline']*100:.2f}% (âm nghĩa là kém hơn). Ridge có xu hướng dự báo cao trong tập này. Chưa có ngày test Qvề > 300 m³/s, nên chưa thể kết luận khả năng dự báo lũ hoặc đỉnh cực đoan.

Ridge từng tốt hơn B0 trên validation 2025 nhưng không giữ được lợi ích trên 2026. Đây là bằng chứng cần xem xét độ ổn định, mùa và thông tin còn thiếu, không phải lý do sửa nhãn hoặc chỉnh tham số theo test.

## Sự kiện và độ nhạy

Nested LOFEO trên phần dữ liệu phát triển: {len(folds)} cụm ứng viên Qvề > 300, nối qua tối đa một ngày thấp có số đo; loại dữ liệu trong vùng đệm 9 ngày ở hai phía. Ridge thắng {sum(f['ridge']['mae']<f['baseline']['mae'] for f in folds)}/{len(folds)} fold. Trung bình MAE theo fold: baseline {sum(f['baseline']['mae'] for f in folds)/len(folds):.3f}, Ridge {sum(f['ridge']['mae'] for f in folds)/len(folds):.3f} m³/s. Đây là trung bình đều theo cụm, không phải MAE theo toàn bộ ngày.

Sự kiện chưa được nghiệp vụ xác nhận. LOFEO có dùng những sự kiện xảy ra sau trận đang được giữ lại để huấn luyện, nên chỉ là kiểm tra khả năng khái quát hồi cứu, không phải đánh giá dự báo vận hành tại thời điểm trận đó.

Kịch bản chậm thêm một ngày (lag=2), đã định trước như phép thử độ nhạy, cho MAE test B0={s['test_2026']['B0_persistence']['mae']:.3f}, Ridge={s['test_2026']['Ridge_selected_on_2025']['mae']:.3f} m³/s. Không chọn kịch bản bằng điểm test.

## Kiểm tra kỹ thuật và artifact

Artifact Ridge là JSON chứa hệ số, trung vị, tham số chuẩn hóa và checksum; không cần scikit-learn lúc suy luận. Sai khác tối đa với dự báo scikit-learn trong kiểm tra tương đương là {r['portable_artifact_max_abs_difference']:.3g} m³/s. Chưa benchmark trên Orange Pi.

File mô hình được đánh dấu chưa đủ điều kiện production. CLI mặc định trả baseline B0 thử nghiệm; chỉ dùng Ridge khi yêu cầu rõ `--allow-unqualified-ridge` cho nghiên cứu. Thiếu lịch sử Qvề hoặc dữ liệu quá cũ thì trả `unavailable`.

Dataset CSV, manifest, snapshot nguồn, dự báo test và báo cáo JSON được giữ local ngoài Git. Checksum dataset: `{m['dataset_sha256']}`. Không tải dataset nghiệp vụ hoặc credential lên dịch vụ ngoài.

## Kết luận nghiệm thu

- Đạt phần xây dựng pipeline hồi cứu, kiểm thử tính nhân quả, chuẩn hóa chỉ từ tập huấn luyện và suy luận portable tương đương scikit-learn.
- **Chưa đạt năng lực mô hình Ridge để thay baseline hoặc đưa vào vận hành chính thức.**
- Chưa xác minh thời điểm dữ liệu lịch sử thực sự sẵn có, ý nghĩa số 0/thiếu của mưa cũ, toàn bộ mốc ngày Qcm và khả năng bắt đỉnh trên test độc lập.
- Không huấn luyện lặp để đuổi theo test 2026. Giai đoạn này đã được xem kết quả; phiên bản tiếp theo cần tập xác thực được thiết kế trên dữ liệu phát triển và một giai đoạn tương lai mới làm kiểm tra cuối.

Hướng tiếp theo: xác minh nguồn và độ trễ; duy trì dự báo baseline được ghi trước kết quả trong chế độ theo dõi thử; tích lũy các đợt mưa–Qvề mới và dự báo NWP đúng thời điểm. Chỉ xét thêm mô hình phi tuyến hoặc quantile khi có giao thức đánh giá và tập test mới. Không phát lệnh vận hành hồ từ bản thử nghiệm này.

Biểu đồ: [evaluation.png]({chart.resolve().as_posix()}).
"""
    args.report.write_text(text, encoding="utf-8")
    print(str(args.report))
    print(str(chart))


if __name__ == "__main__":
    main()
