# -*- coding: utf-8 -*-
"""zv_cats — איזו קטגוריה מתאימה לכותר, לפי הנתונים של TMDB בלבד.
הקטגוריות עצמן אינן כתובות כאן: נותנים את השמות שקיימים באתר, וכל שם מתורגם לכלל
(«סדרות טורקיות» → סדרה, טורקיה). שם שאין לו כלל מוחזר ב-unknown, ולא מנחשים אותו.
"""
import re

# שורש בעברית → (קוד ארץ, שפה שמספיקה לבדה לזיהוי)
LANDS = {"ישראל": ("IL", "he"), "טורק": ("TR", "tr"), "קוריא": ("KR", "ko"), "יפנ": ("JP", "ja"), "הודי": ("IN", "hi"),
         "בוליווד": ("IN", "hi"), "סיני": ("CN", "zh"), "תאילנד": ("TH", "th"), "רוסי": ("RU", "ru"), "איטלק": ("IT", "it"),
         "פולנ": ("PL", "pl"), "יוונ": ("GR", "el"), "גרמנ": ("DE", ""), "צרפת": ("FR", ""), "ספרד": ("ES", ""),
         "מקסיק": ("MX", ""), "ארגנטינ": ("AR", ""), "קולומבי": ("CO", ""), "ברזיל": ("BR", ""), "בריט": ("GB", ""), "אמריקא": ("US", "")}
BRANDS = {"מארוול|מרוול|marvel": "marvel", "(?<![a-z])dc(?![a-z])|די.?סי": r"(?<![a-z])dc(?![a-z])", "פיקסאר|pixar": "pixar",
          "דיסני|disney": "disney|pixar", "מלחמת הכוכבים|star wars": "lucasfilm|star wars"}
# ז'אנר שהוא תמיד הסיווג עצמו; ומול אלה, ז'אנר כללי שנחשב רק כשהוא הראשון ברשימה של TMDB
STRONG = {"אימה": {27}, "דוקו|תיעוד": {99}, "מערבון": {37}, "ריאליטי": {10764}, "אירוח": {10767}, "מלחמ": {10752, 10768}}
WEAK = {"קומדי": {35}, "דרמה": {18}, "אקשן|פעולה": {28, 10759}, "הרפתק": {12, 10759}, "מתח|מותח": {53, 9648}, "פשע": {80},
        "רומנט": {10749}, "מדע בדיוני": {878, 10765}, "פנטזי": {14, 10765}, "מוזיק": {10402}, "היסטור": {36}}
WORDS = {"סטנד.?אפ": "stand-?up comedy", "ספורט": r"\bsports?\b", "חג המולד|כריסמס": "christmas"}
GROWN, TEEN = {"R", "NC-17", "TV-MA"}, {"PG-13", "TV-14"}   # נוער: רק אם TMDB אומר שזה סרט משפחה


def features(d, kind):
    """מה ש-TMDB החזיר (עם keywords ו-content_ratings / release_dates) → הסימנים שמשווים לפיהם."""
    kw = d.get("keywords") or {}
    cert = ""
    for r in (d.get("content_ratings") or {}).get("results") or []:
        if r.get("iso_3166_1") == "US":
            cert = cert or str(r.get("rating") or "")
    for r in (d.get("release_dates") or {}).get("results") or []:
        if r.get("iso_3166_1") == "US":
            cert = next((x["certification"] for x in r.get("release_dates") or [] if x.get("certification")), cert)
    return {"kind": kind, "lang": str(d.get("original_language") or "").lower(),
            "origin": list(d.get("origin_country") or []),
            "made": [c.get("iso_3166_1") for c in d.get("production_countries") or []],
            "genres": [g.get("id") for g in d.get("genres") or []],
            "who": [str(c.get("name") or "").lower() for c in (d.get("production_companies") or []) + (d.get("networks") or [])],
            "words": [str(k.get("name") or "").lower() for k in kw.get("keywords") or kw.get("results") or []],
            "cert": cert}


def from_land(f, cc, lang):
    """הארץ שלו: השפה המקורית, או ארץ המקור הראשונה. או ארץ ההפקה היחידה. שותפה בהפקה אינה מספיקה."""
    return bool(lang and f["lang"] == lang) or f["origin"][:1] == [cc] or f["made"] == [cc]


def is_anime(f):
    return 16 in f["genres"] and (f["lang"] == "ja" or f["origin"][:1] == ["JP"])


def for_kids(f):
    g = set(f["genres"])
    if f["cert"] in GROWN or 27 in g or (f["cert"] in TEEN and not g & {10751, 10762}):
        return False
    if f["kind"] == "tv":
        return 10762 in g or 10751 in g or (16 in g and f["cert"] in ("TV-Y", "TV-Y7", "TV-G"))
    return 10751 in g or (16 in g and f["cert"] in ("", "G", "PG"))


def _rule(name):
    n = str(name).lower()
    for rx, who in BRANDS.items():
        if re.search(rx, n):
            return 50, lambda f: any(re.search(who, x) for x in f["who"] + f["words"])
    for he, (cc, lang) in LANDS.items():
        if he in n:
            return 40, lambda f: from_land(f, cc, lang)
    if "אנימה" in n:
        return 45, is_anime
    if re.search("ילדים|משפחה|מצויר|אנימצי", n):
        return 30, for_kids
    for rx, g in STRONG.items():
        if re.search(rx, n):
            return 20, lambda f: bool(g & set(f["genres"]))
    for rx, w in WORDS.items():
        if re.search(rx, n):
            return 25, lambda f: any(re.search(w, x) for x in f["words"])
    for rx, g in WEAK.items():
        if re.search(rx, n):
            return 10, lambda f: bool(g & set(f["genres"][:1]))
    return None


class Cats:
    def __init__(self, names):
        self.rules, self.general, self.unknown = [], {}, []
        for c in dict.fromkeys(str(x).strip() for x in names if x and str(x).strip() not in ("שידורים חיים", "הכל")):
            kinds = {"tv"} if "סדר" in c else {"movie"} if "סרט" in c else {"tv", "movie"}
            if re.fullmatch("סרטים|סדרות", c):
                self.general[next(iter(kinds))] = c
                continue
            r = _rule(c)
            if r:
                self.rules.append((r[0], c, kinds, r[1]))
            else:
                self.unknown.append(c)
        self.rules.sort(key=lambda r: -r[0])

    def fit(self, f):
        """כל הקטגוריות שמתאימות, הנכונה ביותר ראשונה. הכללית (סרטים/סדרות) רק כשאין אחרת."""
        out = [c for _, c, kinds, ok in self.rules if f["kind"] in kinds and ok(f)]
        return out or [c for c in (self.general.get(f["kind"]),) if c]
