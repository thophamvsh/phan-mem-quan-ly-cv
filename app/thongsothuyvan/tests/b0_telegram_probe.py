"""Run only against a local synthetic Postman simulation; no real credentials."""
import os
import sys
from unittest.mock import patch
import requests
os.environ["DJANGO_SETTINGS_MODULE"] = "app.settings"
os.environ["REALTIME_SNAPSHOT_SCHEDULER_ENABLED"] = "false"
import django
django.setup()
from django.test import override_settings
from thongsothuyvan.inflow_b0_monitor import send_notice

endpoint = sys.argv[1]
if not endpoint.startswith(("http://127.0.0.1:", "http://host.docker.internal:")):
    raise ValueError("Local simulation only")
real_post = requests.post
def local_post(url, **kwargs):
    assert url == "https://api.telegram.org/botTEST/sendMessage"
    return real_post(endpoint + "/botTEST/sendMessage", **kwargs)

with patch("thongsothuyvan.inflow_b0_monitor.requests.post", side_effect=local_post):
    for scenario in ("ok", "denied", "html", "false", "timeout"):
        with override_settings(TELEGRAM_BOT_TOKEN="TEST", TELEGRAM_CHAT_ID=scenario):
            result = send_notice("Synthetic B0 readiness test")
            assert result == ("sent" if scenario == "ok" else "failed"), (scenario, result)
            print(scenario, result, flush=True)
