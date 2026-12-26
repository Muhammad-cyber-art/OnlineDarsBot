import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR = Path(__file__).resolve().parent.parent
# Process environment wins (Compose, tests, or the local launcher).
load_dotenv(BASE_DIR.parent / '.env', override=False, interpolate=False, encoding='utf-8-sig')
LOCAL_DEV = os.getenv('LOCAL_DEV', '0') == '1'
LOCAL_DEMO_ENABLED = LOCAL_DEV and os.getenv('LOCAL_DEMO_ENABLED') == '1'
TUNNEL_ENABLED = LOCAL_DEV and os.getenv('TUNNEL_ENABLED') == '1'
HOTSPOT_ENABLED = LOCAL_DEV and TUNNEL_ENABLED and os.getenv('HOTSPOT_ENABLED') == '1'
SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
DEBUG = os.getenv('DEBUG', '0') == '1'
ALLOWED_HOSTS = [host.strip() for host in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,backend').split(',') if host.strip()]
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'rest_framework', 'users', 'classrooms']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware', 'django.middleware.common.CommonMiddleware']
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
AUTH_USER_MODEL = 'users.User'
DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': os.getenv('POSTGRES_DB', 'lessons'), 'USER': os.getenv('POSTGRES_USER', 'lessons'), 'PASSWORD': os.getenv('POSTGRES_PASSWORD', ''), 'HOST': os.getenv('POSTGRES_HOST', 'postgres'), 'PORT': '5432', 'CONN_MAX_AGE': 20}}
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': os.getenv('REDIS_URL', 'redis://redis:6379/1')}}
if os.getenv('SQLITE_TEST') == '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'test.sqlite3'}}
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
# Separate local development data from tests and production.
if LOCAL_DEV and os.getenv('SQLITE_TEST') != '1':
    local_dir = BASE_DIR.parent / '.local'
    local_dir.mkdir(exist_ok=True)
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': local_dir / 'development.sqlite3'}}
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['users.authentication.SessionAuthentication'], 'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'], 'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.AnonRateThrottle', 'rest_framework.throttling.UserRateThrottle'], 'DEFAULT_THROTTLE_RATES': {'anon': '30/min', 'user': '120/min'}}
USE_TZ = True
TIME_ZONE = 'Asia/Tashkent'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
BOT_TOKEN = os.getenv('BOT_TOKEN', '').strip(" \"'\t\r\n")
BOT_USERNAME = os.getenv('BOT_USERNAME', '').strip(" \"'@\t\r\n")
BOT_INTERNAL_SECRET = os.getenv('BOT_INTERNAL_SECRET', '')
TEACHER_IDS = {int(p) for item in os.getenv('TEACHER_IDS', '').split(',') for p in [item.strip(' "\'\t\r\n')] if p}
# Demo identities are impossible Telegram user IDs and only enabled locally.
if LOCAL_DEV and os.getenv('LOCAL_DEMO_ENABLED') == '1' and os.getenv('SQLITE_TEST') != '1':
    TEACHER_IDS.add(int(os.getenv('LOCAL_DEMO_TEACHER_ID', '-900000001')))
APP_URL = os.getenv('APP_URL', 'https://lessons.example.com')
LIVEKIT_URL = os.getenv('LIVEKIT_URL', 'http://livekit:7880')
LIVEKIT_PUBLIC_URL = os.getenv('LIVEKIT_PUBLIC_URL', 'wss://rtc.example.com')
LIVEKIT_API_KEY = os.getenv('LIVEKIT_API_KEY', '')
LIVEKIT_API_SECRET = os.getenv('LIVEKIT_API_SECRET', '')
MAX_UPLOAD_BYTES = 45 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 0
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_HANDLERS = ['classrooms.uploads.BoundedUploadHandler']

# Demo auth may only run in a separate loopback process, never behind the public tunnel.
if LOCAL_DEMO_ENABLED:
    from urllib.parse import urlsplit
    from django.core.exceptions import ImproperlyConfigured
    demo_origin = urlsplit(APP_URL)
    if TUNNEL_ENABLED or demo_origin.scheme != 'http' or demo_origin.hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ImproperlyConfigured('Demo authentication requires a loopback HTTP APP_URL and TUNNEL_ENABLED=0')

REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].update({'browser_create':'5/min','browser_complete':'30/min'})
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].update({'activity_read':'120/min','chat_send':'20/min'})
