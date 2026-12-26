"""הגדרות קבועות. סודות ומזהים לא כאן, אלא ב-/etc/channel-backup.env"""
import os
from pathlib import Path

NAME = "גיבוי ערוצים"
SOURCE_ID = int(os.environ.get("SOURCE_ID") or 0)
SOURCE_LINK = os.environ.get("SOURCE_LINK", "")        # קישורי הזמנה לא נשמרים בקוד
BACKUP_ID = int(os.environ.get("BACKUP_ID") or 0)
BACKUP_LINK = os.environ.get("BACKUP_LINK", "")
# מי רשאי לשלוט בבוט
MANAGERS = [int(i) for i in os.environ.get("MANAGERS", "").replace(",", " ").split()]

API_ID = int(os.environ.get("API_ID") or 0)
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
BOT_API = os.environ.get("BOT_API", "https://api.telegram.org")

DATA = Path(os.environ.get("DATA_DIR", "/opt/channel-backup/data"))
DB_PATH = DATA / "backup.db"
SESSIONS = DATA / "sessions"
TMP = DATA / "tmp"
SECRET = DATA / "secret"

PART = 512 * 1024
LANES = int(os.environ.get("LANES") or 6)      # חלקים במקביל בכל חשבון
LIMIT = 4000 * PART                            # גודל קובץ מרבי לחשבון רגיל
LIMIT_PREMIUM = 8000 * PART
DISK_RESERVE = int(float(os.environ.get("DISK_RESERVE_GB") or 8) * 1024 ** 3)   # נשאר פנוי תמיד

# קצב. קובץ רגיל: אחד בכל פעם, החשבונות הרגילים לפי תור. קובץ גדול (מעל 2GB): רק חשבון Premium.
SMALL_DAY = 40                                 # קבצים רגילים ביממה, כל החשבונות הרגילים יחד
SHARE = 20                                     # משקל בתור לחשבון בלי מכסה אישית
BIG_DAY = 10                                   # קבצים גדולים ביממה
BIG_BATCH = 3                                  # אחרי כל כך הרבה גדולים ברצף, הפסקה ארוכה
SMALL_GAP = (12 * 60, 28 * 60)                 # הפסקה אקראית בין קבצים רגילים, בשניות
BIG_GAP = (10 * 60, 20 * 60)                   # בין קבצים גדולים באותה מנה
BIG_BREAK = (4.5 * 3600, 5.5 * 3600)           # בין מנה למנה. מתקצר לבד כשמעלים את המכסה
BIG_WORK = 1.4 * 3600                          # הערכה: כמה זמן לוקחת מנה אחת
EXTRA_GAP = (3 * 60, 6 * 60)                   # בין קבצים שנוספו בכפתור "העלה עוד"
EXTRA_MAX = (20, 10)                           # כמה אפשר להוסיף ביממה: רגילים, גדולים
MAX_ATTEMPTS = 5
SCAN_EVERY = 60


def make_dirs():
    for d in (DATA, SESSIONS, TMP, SECRET):
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
