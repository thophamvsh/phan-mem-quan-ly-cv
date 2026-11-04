"""Isolated smoke test only: use a disposable Redis, never a production broker.

Usage: python scripts/check_celery_redis.py redis://test-redis:6379/0
Tests real task delivery, result backend and django-redis cache compatibility.
Does not import project settings or business tasks.
"""
import os
import sys
import uuid
from importlib.metadata import version

from celery import Celery
from celery.contrib.testing.worker import start_worker
from django.conf import settings
from django.core.cache import caches


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Supply a disposable Redis URL (never production)")
    # Docker images set this globally; do not activate Celery's Django project fixer.
    os.environ.pop("DJANGO_SETTINGS_MODULE", None)
    broker = sys.argv[1]
    queue = "dependency-smoke-" + uuid.uuid4().hex
    app = Celery("dependency_smoke", broker=broker, backend=broker)
    app.conf.update(task_default_queue=queue, broker_connection_timeout=5)

    @app.task(name="dependency_smoke.add")
    def add(a, b):
        return a + b

    with start_worker(app, pool="solo", perform_ping_check=False, shutdown_timeout=15):
        result = add.delay(19, 23)
        assert result.get(timeout=20) == 42
        result.forget()
        print("PASS: Celery worker consumed task and Redis returned result")

    settings.configure(CACHES={"default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": broker,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }})
    cache = caches["default"]
    try:
        cache.set(queue, "ok", timeout=30)
        assert cache.get(queue) == "ok"
        print("PASS: django-redis cache set/get")
    finally:
        cache.delete(queue)
        cache.close()
        app.close()
    print({p: version(p) for p in ("celery", "kombu", "redis", "django-redis")})


if __name__ == "__main__":
    main()
