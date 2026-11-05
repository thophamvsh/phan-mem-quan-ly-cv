import os
import ipaddress
from pathlib import Path
from datetime import timedelta
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


load_env_file(BASE_DIR.parent / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_required(name: str) -> str:
    """Return a required environment value or stop startup with a clear error."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(
            f"Missing required environment variable: {name}"
        )
    return value


def env_int_range(name: str, default: int, minimum: int, maximum: int) -> int:
    raw_value = os.environ.get(name, str(default))
    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ImproperlyConfigured(
            f"{name} must be between {minimum} and {maximum}"
        )
    return value


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-dev-only-change-me")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

KHO_BACKEND_BASE_URL = os.environ.get("KHO_BACKEND_BASE_URL", "http://localhost:8000")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
AI_TOOLS_PROVIDER = os.environ.get("AI_TOOLS_PROVIDER", "openai")
AI_TOOLS_OPENAI_MODEL = os.environ.get("AI_TOOLS_OPENAI_MODEL", "gpt-4o-mini")
AI_TOOLS_DEEPSEEK_MODEL = os.environ.get("AI_TOOLS_DEEPSEEK_MODEL", "deepseek-chat")
AI_TOOLS_ANTHROPIC_MODEL = os.environ.get("AI_TOOLS_ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")

DOCUMENTS_USE_CELERY = env_bool("DOCUMENTS_USE_CELERY", False)
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_TIMEZONE = os.environ.get("CELERY_TIMEZONE", "Asia/Ho_Chi_Minh")
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = int(os.environ.get("CELERY_TASK_TIME_LIMIT", "1800"))
# Cài đặt thời gian lưu trữ log (theo ngày). Mặc định là 180 ngày. Các log cũ hơn sẽ bị xóa tự động.
LOG_RETENTION_DAYS = int(os.environ.get("LOG_RETENTION_DAYS", "180"))
ACTIVITY_LOG_RETENTION_DAYS = env_int_range(
    "ACTIVITY_LOG_RETENTION_DAYS", 90, 1, 36500
)
DATA_AUDIT_RETENTION_DAYS = env_int_range(
    "DATA_AUDIT_RETENTION_DAYS", 180, 1, 36500
)
DATA_SYNC_AUDIT_RETENTION_DAYS = env_int_range(
    "DATA_SYNC_AUDIT_RETENTION_DAYS", 90, 1, 36500
)
USER_MANAGEMENT_AUDIT_RETENTION_DAYS = env_int_range(
    "USER_MANAGEMENT_AUDIT_RETENTION_DAYS", 730, 1, 36500
)
AUDIT_ARCHIVE_ENABLED = env_bool("AUDIT_ARCHIVE_ENABLED", False)
AUDIT_ARCHIVE_DIR = os.environ.get(
    "AUDIT_ARCHIVE_DIR",
    str(BASE_DIR.parent / "vol" / "audit-archives"),
)
AUDIT_PURGE_BATCH_SIZE = env_int_range(
    "AUDIT_PURGE_BATCH_SIZE", 1000, 1, 10000
)
AUDIT_PURGE_MAX_RECORDS_PER_RUN = env_int_range(
    "AUDIT_PURGE_MAX_RECORDS_PER_RUN", 10000, 1, 1000000
)

# Forwarding headers are security-sensitive. Ignore them unless the immediate
# peer belongs to an explicitly configured trusted proxy network.
TRUST_PROXY_HEADERS = env_bool("TRUST_PROXY_HEADERS", False)
TRUSTED_PROXY_CIDRS = tuple(
    value.strip()
    for value in os.environ.get("TRUSTED_PROXY_CIDRS", "").split(",")
    if value.strip()
)
for proxy_cidr in TRUSTED_PROXY_CIDRS:
    try:
        ipaddress.ip_network(proxy_cidr, strict=False)
    except ValueError as exc:
        raise ImproperlyConfigured(
            f"Invalid network in TRUSTED_PROXY_CIDRS: {proxy_cidr}"
        ) from exc
if TRUST_PROXY_HEADERS and not TRUSTED_PROXY_CIDRS:
    raise ImproperlyConfigured(
        "TRUSTED_PROXY_CIDRS is required when TRUST_PROXY_HEADERS=true"
    )

from celery.schedules import crontab

RAIN_FORECAST_ENABLED = env_bool("RAIN_FORECAST_ENABLED", False)
OPEN_METEO_BASE_URL = os.environ.get("OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1/forecast")
OPEN_METEO_API_KEY = os.environ.get("OPEN_METEO_API_KEY", "")
RAIN_FORECAST_STALE_HOURS = 6
RAIN_FORECAST_ALLOW_LOCAL_TEST = False

CELERY_BEAT_SCHEDULE = {
    "refresh-rain-forecast": {
        "task": "thongsothuyvan.tasks.refresh_rain_forecast_task",
        "schedule": crontab(hour="*/3", minute=15),
    },
    "save-realtime-snapshots-half-hourly": {
        "task": "thongsothuyvan.tasks.save_all_realtime_snapshots_task",
        "schedule": crontab(minute="0,30"),
    },
    "sync-vrain-rainfall-daily": {
        "task": "thongsothuyvan.tasks.sync_vrain_daily_rainfall_task",
        "schedule": crontab(hour=7, minute=0),
    },
    "clear-old-logs-daily": {
        "task": "core.tasks.clear_old_logs_task",
        "schedule": crontab(hour=2, minute=0),
    },
}

INSTALLED_APPS = [
    'corsheaders',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'django_filters',
    'import_export',
    'django.contrib.postgres',
    'tochuc.apps.TochucConfig',
    'core',
    'khovattu',
    'nhatkyvanhanh',
    'quanlycatruc.apps.QuanLyCaTrucConfig',
    'quanlyvanhanh',
    'thongsothuyvan.apps.ThongsothuyvanConfig',
    'ai_tools.apps.AiToolsConfig',
    'documents.apps.DocumentsConfig',
    'drf_spectacular',
    'auditlog',
]
MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.DRFAuthenticationMiddleware',
    'core.middleware.LegacyApiDeprecationMiddleware',
    'auditlog.middleware.AuditlogMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


ROOT_URLCONF = 'app.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'app.wsgi.application'
ASGI_APPLICATION = 'app.asgi.application'

if os.environ.get('DB_HOST') and not env_bool('SQLITE'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'NAME': os.environ.get('DB_NAME', 'devdb'),
            'USER': os.environ.get('DB_USER', 'devuser'),
            'PASSWORD': os.environ.get('DB_PASS', 'changeme'),
            'PORT': os.environ.get('DB_PORT', '5432'),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
USE_X_ACCEL_REDIRECT = env_bool('USE_X_ACCEL_REDIRECT', False)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'core.User'

CORS_ALLOW_CREDENTIALS = env_bool('CORS_ALLOW_CREDENTIALS', True)
CORS_ALLOW_ALL_ORIGINS = env_bool('CORS_ALLOW_ALL_ORIGINS', False)
CORS_ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get('CORS_ALLOWED_ORIGINS', '').split(',') if origin.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()
]

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': os.environ.get('REDIS_CACHE_URL', 'redis://redis:6379/1'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        },
    }
}

REST_FRAMEWORK = {
    'EXCEPTION_HANDLER': 'core.exceptions.api_exception_handler',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'core.account_auth.AccountJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'URL_FORMAT_OVERRIDE': None,
    'DEFAULT_THROTTLE_RATES': {
        'register': os.environ.get('THROTTLE_REGISTER_RATE', '3/hour'),
        'login': os.environ.get('THROTTLE_LOGIN_RATE', '5/minute'),
        'token': os.environ.get('THROTTLE_TOKEN_RATE', '20/minute'),
        'ai': os.environ.get('THROTTLE_AI_RATE', '20/hour'),
        'monthly_switch_qr_resolve': os.environ.get(
            'THROTTLE_MONTHLY_SWITCH_QR_RESOLVE_RATE', '60/minute'
        ),
        'monthly_switch_qr_save': os.environ.get(
            'THROTTLE_MONTHLY_SWITCH_QR_SAVE_RATE', '30/minute'
        ),
        'weekly_switch_qr_read': os.environ.get(
            'THROTTLE_WEEKLY_SWITCH_QR_READ_RATE', '60/minute'
        ),
        'weekly_switch_qr_write': os.environ.get(
            'THROTTLE_WEEKLY_SWITCH_QR_WRITE_RATE', '30/minute'
        ),
    },
}

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

SIMPLE_JWT = {
    'TOKEN_OBTAIN_SERIALIZER': 'core.account_auth.AccountTokenObtainPairSerializer',
    'TOKEN_REFRESH_SERIALIZER': 'core.account_auth.AccountTokenRefreshSerializer',
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'VERIFYING_KEY': None,
    'AUDIENCE': None,
    'ISSUER': None,
    'JWK_URL': None,
    'LEEWAY': 0,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'USER_AUTHENTICATION_RULE': 'rest_framework_simplejwt.authentication.default_user_authentication_rule',
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_TYPE_CLAIM': 'token_type',
    'JTI_CLAIM': 'jti',
    'SLIDING_TOKEN_REFRESH_EXP_CLAIM': 'refresh_exp',
    'SLIDING_TOKEN_LIFETIME': timedelta(minutes=5),
    'SLIDING_TOKEN_REFRESH_LIFETIME': timedelta(days=1),
}

AUTH_COOKIE_NAME = os.environ.get('AUTH_COOKIE_NAME', 'refresh_token')
AUTH_COOKIE_SECURE = env_bool('AUTH_COOKIE_SECURE', not env_bool('DEBUG', False))
AUTH_COOKIE_SAMESITE = os.environ.get('AUTH_COOKIE_SAMESITE', 'Lax')
AUTH_COOKIE_PATH = os.environ.get('AUTH_COOKIE_PATH', '/api/v1/auth/')
AUTH_COOKIE_DOMAIN = os.environ.get('AUTH_COOKIE_DOMAIN') or None

if AUTH_COOKIE_SAMESITE not in ('Lax', 'Strict', 'None'):
    raise ImproperlyConfigured('AUTH_COOKIE_SAMESITE must be Lax, Strict, or None')
if not AUTH_COOKIE_PATH.startswith('/'):
    raise ImproperlyConfigured('AUTH_COOKIE_PATH must start with /')
if AUTH_COOKIE_SAMESITE == 'None' and not AUTH_COOKIE_SECURE:
    raise ImproperlyConfigured('AUTH_COOKIE_SECURE must be True when SameSite=None')

# =============================
# Telegram Notifications
# =============================
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# =============================
# AI Tools Configurations
# =============================
AI_TOOLS_RATED_POWER_MAP = {
    "SH": 37.0,   # Sông Hinh: 37 MW/tổ máy
    "VS": 33.0,   # Vĩnh Sơn: 33 MW/tổ máy
    "TKT": 110.0, # Thượng Kon Tum: 110 MW/tổ máy
}

AI_TOOLS_RAINFALL_STATIONS = {
    "songhinh": [
        "Xa_Ea_M_doan",
        "Thon_10_Xa_Ea_M_Doal",
        "UBND_xa_Song_Hinh",
        "Cu_Kroa",
        "Xa_Ea_Trang",
        "Dap_Tran",
    ],
    "vinhson": [
        "Ho_A_TD_Vinh_Son",
        "Ho_B_TD_Vinh_Son",
        "Ho_C_TD_Vinh_Son",
    ],
}

# Nang gioi han parameter gui len tu form Django Admin de tránh loi TooManyFieldsSent khi xử lý bảng dữ liệu lớn
DATA_UPLOAD_MAX_NUMBER_FIELDS = 50000




# Parallel VRAIN evidence collection. Never infer interval semantics from cadence alone.
VRAIN_HISTORY_ENABLED = env_bool("VRAIN_HISTORY_ENABLED", False)
VRAIN_INTERVAL_CONTRACT_VERIFIED = env_bool("VRAIN_INTERVAL_CONTRACT_VERIFIED", False)
VRAIN_HISTORY_BASE_URL = "https://kttv-open.vrain.vn/v1/stations/stats"
VRAIN_HISTORY_ALLOW_LOCAL_TEST = False
CELERY_BEAT_SCHEDULE["capture-vrain-history"] = {
    "task": "thongsothuyvan.tasks.sync_vrain_history_task",
    "schedule": crontab(minute="2,12,22,32,42,52"),
}

VRAIN_HISTORY_HTTP_TIMEOUT = env_int_range("VRAIN_HISTORY_HTTP_TIMEOUT", 20, 1, 60)


# Prospective SH B0 shadow forecasts only; manual commands remain available.
INFLOW_B0_SH_ENABLED = env_bool("INFLOW_B0_SH_ENABLED", False)
INFLOW_B0_SH_MAX_SOURCE_AGE_DAYS = env_int_range("INFLOW_B0_SH_MAX_SOURCE_AGE_DAYS", 2, 1, 7)
if INFLOW_B0_SH_ENABLED:
    CELERY_BEAT_SCHEDULE["check-sh-b0-input"] = {
        "task": "thongsothuyvan.tasks.check_inflow_b0_sh_task",
        "schedule": crontab(hour=7, minute=15),
    }
    CELERY_BEAT_SCHEDULE["reconcile-sh-b0-shadow-retry"] = {
        "task": "thongsothuyvan.tasks.reconcile_inflow_b0_sh_task",
        "schedule": crontab(hour=9, minute=15),
    }
    CELERY_BEAT_SCHEDULE["publish-sh-b0-shadow"] = {
        "task": "thongsothuyvan.tasks.publish_inflow_b0_sh_task",
        "schedule": crontab(hour=7, minute=30),
    }
    CELERY_BEAT_SCHEDULE["reconcile-sh-b0-shadow"] = {
        "task": "thongsothuyvan.tasks.reconcile_inflow_b0_sh_task",
        "schedule": crontab(hour=7, minute=45),
    }
