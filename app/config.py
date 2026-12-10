# FILE: app/config.py
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./construction_sms.db")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-in-production-kenya-csms-2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 720
DEFAULT_OVERTIME_MULTIPLIER = 1.5
STANDARD_HOURS_PER_DAY = 8.0