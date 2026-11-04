# =========================================
# Stage 1: Builder (build wheels/venv)
# =========================================
FROM python:3.12-slim AS builder

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# toolchain & headers để build các gói có C-extension (psycopg2, Pillow, cryptography…)
RUN apt-get -o Acquire::ForceIPv4=true update && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
    build-essential libpq-dev git curl && \
    rm -rf /var/lib/apt/lists/*

# venv riêng tại /opt/venv
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# chỉ copy requirements để tối ưu cache
COPY requirements.txt requirements.dev.txt /tmp/
RUN pip install --no-binary=:all: psycopg2==2.9.9


# cài dependencies (prod + optional dev)
ARG DEV=false
ARG TARGETARCH
RUN pip install --upgrade pip setuptools wheel && \
    ARCH=$(uname -m) && \
    if [ "$TARGETARCH" = "arm64" ] || [ "$TARGETARCH" = "arm" ] || [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "armv7l" ] || [ "$ARCH" = "armv6l" ]; then \
        echo "Detected ARM architecture ($TARGETARCH / $ARCH). Removing docling from requirements.txt to prevent compilation / OOM errors on Raspberry Pi..."; \
        python -c "import pathlib; p = pathlib.Path('/tmp/requirements.txt'); p.write_text('\n'.join(line for line in p.read_text().splitlines() if 'docling' not in line));"; \
    fi && \
    pip install -r /tmp/requirements.txt && \
    if [ "$DEV" = "true" ]; then pip install -r /tmp/requirements.dev.txt; fi && \
    pip check && \
    python -c "from types import SimpleNamespace; from kombu.transport.redis import Channel; Channel._get_client(SimpleNamespace(global_keyprefix=''))" && \
    rm -rf /root/.cache /tmp/*


# =========================================
# Stage 2: Production runtime
# =========================================
FROM python:3.12-slim AS production

ENV PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:/scripts:$PATH" \
    DJANGO_SETTINGS_MODULE=app.settings

# Đợi builder hoàn tất trước khi cài gói runtime, tránh hai apt chạy song song trên ARM.
COPY --from=builder /opt/venv /opt/venv

# chỉ cài runtime libs tối thiểu
RUN apt-get -o Acquire::ForceIPv4=true update && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
    libpq5 libjpeg62-turbo libmagic1 zlib1g tzdata curl bash git \
    poppler-utils tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng && \
    rm -rf /var/lib/apt/lists/*

# user không phải root
RUN addgroup --system django && adduser --system --ingroup django django

# thư mục ứng dụng & volumes
RUN mkdir -p /app /vol/web/static /vol/web/media /vol/web/logs && \
    chown -R django:django /app /vol && \
    chmod -R 755 /vol

# copy scripts trước (để giữ cache tốt hơn)
COPY --chown=django:django ./scripts /scripts
RUN chmod -R +x /scripts

# copy mã nguồn
COPY --chown=django:django ./app /app

WORKDIR /app
EXPOSE 8000
USER django

# healthcheck (cần /health/ trên Django)
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
  CMD curl -fsS http://localhost:8000/health/ || exit 1

# lệnh mặc định (run.sh sẽ chọn gunicorn/runserver theo DEBUG)
CMD ["run.sh"]


# =========================================
# Stage 3: Development runtime (tùy chọn)
# =========================================
FROM production AS development

USER root
RUN apt-get -o Acquire::ForceIPv4=true update && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
    vim nano htop jq tree && \
    rm -rf /var/lib/apt/lists/*
USER django

CMD ["run-dev.sh"]
