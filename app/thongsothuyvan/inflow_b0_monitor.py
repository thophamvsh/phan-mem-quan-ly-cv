"""Daily production readiness; notifications never block publication."""
from datetime import timedelta
import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .inflow_b0_models import InflowB0InputCheck, InflowB0Run
from .inflow_b0_services import VN, finite_nonnegative, production_rows, unique_daily_sources


def send_notice(text):
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    chat = getattr(settings, "TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        return "not_configured"
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text}, timeout=(3, 10), allow_redirects=False,
        )
        data = response.json() if response.ok else None
        return "sent" if isinstance(data, dict) and data.get("ok") is True else "failed"
    except (requests.RequestException, ValueError):
        # Never log exception URLs (they contain the bot token).
        return "failed"


def check_input(*, manual=False, notify=True):
    if not manual and not settings.INFLOW_B0_SH_ENABLED:
        return {"status": "disabled"}
    now = timezone.now()
    today = now.astimezone(VN).date()
    day = today - timedelta(days=1)
    with transaction.atomic():
        InflowB0InputCheck.objects.get_or_create(day=day)
        state = InflowB0InputCheck.objects.select_for_update().get(day=day)
        rows = list(production_rows(now).filter(ngay=day))
        status = ("missing" if not rows else "duplicate" if len(rows) != 1
                  else "invalid" if finite_nonnegative(rows[0].cot_i) is None else "ready")
        candidates = unique_daily_sources(production_rows(now).filter(
            ngay__lt=today,
            ngay__gte=today-timedelta(days=settings.INFLOW_B0_SH_MAX_SOURCE_AGE_DAYS),
        ))
        source = next((r for r in candidates if finite_nonnegative(r.cot_i) is not None), None)
        details = {"day": str(day), "status": status, "rows": len(rows),
                   "source_day": str(source.ngay) if source else None,
                   "source_qve": finite_nonnegative(source.cot_i) if source else None}
        alert_key = status
        should_send = (status != "ready" and alert_key not in state.sent_statuses
                       or status == "ready" and state.sent_statuses and "recovered" not in state.sent_statuses)
        delivery = "not_needed"
        if notify and should_send:
            text = (f"SH B0: Qve san xuat {day}: {status}. "
                    f"Nguon B0 hien co: {details['source_day'] or 'khong co'}. "
                    "Kiem tra/dong bo Thong so san xuat; khong dien 0 thay du lieu thieu.")
            delivery = send_notice(text)
            if delivery == "sent":
                state.sent_statuses.append("recovered" if status == "ready" else alert_key)
        state.status = status
        state.checked_at = now
        state.details = details
        state.delivery_status = delivery
        state.save()
        InflowB0Run.objects.create(action="preflight", trigger="manual" if manual else "scheduled",
                                  started_at=now, finished_at=timezone.now(), status=status,
                                  details={**details, "notification": delivery})
    return {**details, "notification": delivery}
