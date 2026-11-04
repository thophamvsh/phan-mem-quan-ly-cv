from django.db import migrations

POINTS = (
    (
        "songhinh_036605",
        "Thôn 10 Ea M’Đoal",
        "036605",
        "12.791422",
        "108.929139",
    ),
    ("songhinh_036606", "Ea M’đoan", "036606", "12.765636", "108.889556"),
    ("songhinh_036607", "Ea Trang", "036607", "12.620500", "108.829553"),
    ("songhinh_036608", "Cư Króa", "036608", "12.723367", "108.793156"),
    (
        "songhinh_036620",
        "UBND xã Sông Hinh",
        "036620",
        "12.817322",
        "108.950100",
    ),
)


def seed(apps, schema_editor):
    location = apps.get_model("thongsothuyvan", "RainForecastLocation")
    for code, name, station, latitude, longitude in POINTS:
        location.objects.using(schema_editor.connection.alias).get_or_create(
            code=code,
            defaults={
                "plant": "songhinh",
                "name": "Sông Hinh — " + name,
                "station_code": station,
                "latitude": latitude,
                "longitude": longitude,
                "enabled": True,
                "note": "Điểm dự báo theo tọa độ trạm VRAIN; chưa phải mưa bình quân lưu vực. Phạm vi đại diện cần kiểm chứng.",
            },
        )


class Migration(migrations.Migration):
    dependencies = [("thongsothuyvan", "0025_inflow_b0_shadow")]
    # Keep collected history on rollback; disable points explicitly if needed.
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
