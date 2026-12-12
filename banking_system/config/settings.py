"""Development settings for the banking demonstration."""

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
WORK_DIR = Path(os.environ.get("BANKFRAUD_WORK_DIR", PROJECT_DIR))
SECRET_KEY = os.environ.get("BANKFRAUD_SECRET_KEY", "bankfraudlab-local-development")
DEBUG = os.environ.get("BANKFRAUD_DEBUG") == "1"
ALLOWED_HOSTS = os.environ.get("BANKFRAUD_HOSTS", "localhost,127.0.0.1").split(",")
PUBLIC_DEMO = False
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "transactions",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": [
                  "django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth",
                  "django.contrib.messages.context_processors.messages",
                  "config.context.demo_mode",
              ]}}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME":
                         os.environ.get("BANKFRAUD_DATABASE", str(WORK_DIR / "banking.sqlite3"))}}
REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"]}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
USE_TZ = False
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "transaction"
LOGOUT_REDIRECT_URL = "login"
