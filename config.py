import os

from dotenv import load_dotenv


load_dotenv(override=False)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    BASE_URL = os.getenv("BASE_URL", "http://localhost:5000")
    PUBLIC_HOST_SUFFIXES = os.getenv("PUBLIC_HOST_SUFFIXES", ".trycloudflare.com")
    VERIFY_RATE_LIMIT = int(os.getenv("VERIFY_RATE_LIMIT", "120"))
    DATABASE = os.getenv("DATABASE", "instance/praman.db")
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    CERT_BATCH_LIMIT = int(os.getenv("CERT_BATCH_LIMIT", "300"))
    ALLOW_SIGNUP = os.getenv("ALLOW_SIGNUP", "1") == "1"
    ADMIN_USER = os.getenv("ADMIN_USER", "admin")
    ADMIN_PASS = os.getenv("ADMIN_PASS", "change-me")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
