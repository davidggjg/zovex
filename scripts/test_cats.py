# python3 scripts/test_cats.py — הכללים של zv_cats. הנתונים כאן כתובים ביד בצורה של TMDB, לא נמשכו ממנו.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vps-bot"))
from zv_cats import Cats, features
KM, KT = "סרטים לילדים (מתאים גם למשפחה)", "סדרות לילדים"
C = Cats(["סרטים", "סדרות", "סדרות ישראליות", "סרטים ישראלים", "סדרות טורקיות", KM, KT, "אנימה", "מארוול", "אימה", "שידורים חיים", "מיוחדים"])
def t(kind, lang, origin, genres, cert="", who=(), made=(), words=()):
    r = [{"iso_3166_1": "US", "rating": cert, "release_dates": [{"certification": cert}]}]
    return C.fit(features({"original_language": lang, "origin_country": origin, "genres": [{"id": g} for g in genres], "production_countries": [{"iso_3166_1": c} for c in made],
        "production_companies": [{"name": w} for w in who], "keywords": {"keywords": [{"name": w} for w in words]}, "content_ratings" if kind == "tv" else "release_dates": {"results": r}}, kind))
bad = 0
for n, got, want in [
  ("סדרה ישראלית", t("tv", "he", ["IL"], [18]), ["סדרות ישראליות"]), ("סרט ישראלי", t("movie", "he", ["IL"], [35]), ["סרטים ישראלים"]),
  ("ישראלי בערבית", t("movie", "ar", ["IL"], [18]), ["סרטים ישראלים"]), ("הפקה משותפת באנגלית", t("movie", "en", ["US"], [28], made=["US", "IL"]), ["סרטים"]),
  ("ארץ מקור ישראל, אנגלית", t("movie", "en", ["IL", "US"], [28]), ["סרטים ישראלים"]), ("ישראל שנייה ברשימה, אנגלית", t("movie", "en", ["US", "IL"], [28]), ["סרטים"]), ("סדרה טורקית", t("tv", "tr", ["TR"], [18]), ["סדרות טורקיות"]),
  ("סרט טורקי = סרטים רגיל", t("movie", "tr", ["TR"], [18]), ["סרטים"]), ("ישראלי לילדים", t("tv", "he", ["IL"], [10762]), ["סדרות ישראליות", KT]),
  ("אנימה", t("tv", "ja", ["JP"], [16, 10759], "TV-14"), ["אנימה"]), ("סרט אנימה משפחתי", t("movie", "ja", ["JP"], [16, 10751], "G"), ["אנימה", KM]),
  ("אנימציה למבוגרים", t("tv", "en", ["US"], [16, 35], "TV-MA"), ["סדרות"]), ("אנימציה בלי דירוג", t("tv", "en", ["US"], [16, 35]), ["סדרות"]),
  ("מצויר לילדים", t("tv", "en", ["US"], [16], "TV-Y7"), [KT]), ("סרט משפחה", t("movie", "en", ["US"], [16, 10751], "PG"), [KM]),
  ("אנימציה R", t("movie", "en", ["US"], [16, 35], "R"), ["סרטים"]), ("מארוול", t("movie", "en", ["US"], [28], "PG-13", ["Marvel Studios"]), ["מארוול"]),
  ("משפחה PG-13", t("movie", "en", ["US"], [35, 10751], "PG-13"), [KM]), ("אנימציה PG-13 בלי משפחה", t("movie", "en", ["US"], [16, 28], "PG-13"), ["סרטים"]), ("הופק רק בישראל", t("movie", "en", ["US"], [35], made=["IL"]), ["סרטים ישראלים"]),
  ("אימה", t("movie", "en", ["US"], [27, 53], "R"), ["אימה"]), ("אימה ישראלי", t("movie", "he", ["IL"], [27]), ["סרטים ישראלים", "אימה"]), ("סדרה רגילה", t("tv", "en", ["US"], [80, 18], "TV-MA"), ["סדרות"]),
  ("בלי כלל", C.unknown, ["מיוחדים"]), ("קוריאני", Cats(["סדרות", "סדרות קוריאניות"]).fit(features({"original_language": "ko", "origin_country": ["KR"]}, "tv")), ["סדרות קוריאניות"])]:
    k = got == want; bad += not k; print("✅" if k else "❌", n, got, "" if k else f"ציפיתי {want}")
sys.exit(bool(bad))
