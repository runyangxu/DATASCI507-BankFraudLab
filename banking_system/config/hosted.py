"""Settings for the public demo with a dedicated synthetic database."""

import os

from .settings import *  # noqa: F403

PUBLIC_DEMO = True
DEBUG = False
SECRET_KEY = os.environ["BANKFRAUD_SECRET_KEY"]
host = os.environ.get("SPACE_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if host:
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, host]  # noqa: F405
    CSRF_TRUSTED_ORIGINS = [f"https://{host}"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_SECURE = bool(host)
SESSION_COOKIE_SECURE = bool(host)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024
