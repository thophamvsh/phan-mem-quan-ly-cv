"""One explicit production source for offline exports and audits."""
from django.db.models import F
from django.db.models.functions import TruncDate
from .inflow_b0_services import VN
from .models import ThongsoSanxuat

SCHEMA = "sh-production-source-v2"
QVE_SOURCE = "ThongsoSanxuat.cot_i"


def hydrology_rows():
    # Keep normalized feature keys; metadata identifies the real table.
    return list(ThongsoSanxuat.objects.filter(nha_may="songhinh").annotate(
        ngay=TruncDate("thoi_gian", tzinfo=VN),
        qve=F("cot_i"), muc_nuoc_ho=F("cot_g"),
    ).order_by("thoi_gian", "pk").values(
        "id", "ngay", "qve", "muc_nuoc_ho", "created_at", "updated_at"
    ))
