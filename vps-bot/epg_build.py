#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
בונה לוח שידורים (EPG) לערוצי השידור החי ומגיש אותו כקובץ מטמון epg.json.

מקורות:
  • וואלה  (dal.walla.co.il) — בקשה אחת ל-yes ואחת ל-HOT מחזירה את הלוח של
    *כל* הערוצים בבת אחת. זהו המקור העיקרי.
  • isramedia (www.isramedia.net) — משלים ערוצים שוואלה מפספסת (ספורט 2/3/4,
    ערוץ 24, C14). בקשה per-ערוץ, HTML בקידוד windows-1255.
  • HOT (www.hot.net.il) — 208 ערוצים, יומיים קדימה, בשתי בקשות. נמשך
    אוטומטית. הם חוסמים גישה מחוץ לישראל (302 לדף הבית לכל בקשה, גם
    ל-robots.txt), אבל מהשרת שלנו ברמת גן זה עובר — נמדד 9.5MB תשובה.
  • yes (svc.yes.co.il) — תצלום ידני. Akamai חוסם שם כל גישה שאינה דפדפן
    אמיתי, כולל חיקוי טביעת TLS, ולכן הקובץ נאסף מהדפדפן (yes_harvest.js).
    התצלום מחזיק כיומיים, ולכן הוא לעולם לא המקור היחיד לערוץ — ראה FALLBACK.

מפתח לכל ערוץ = ה-slug (custom_slug) שלנו, כדי שהאתר/אפליקציה יתאימו לפי slug.
הזמנים נשמרים כ-epoch (שניות UTC) — הלקוח מחשב "עכשיו/הבא" מול השעון שלו, כך
שהלוח נשאר טרי גם בין ריצות. מריצים כל 2-3 שעות (cron / systemd timer).

הרצה:  python3 epg_build.py            → כותב /opt/zovex-bot/data/epg.json
        python3 epg_build.py --stdout   → מדפיס סיכום בלבד
"""
import json, re, sys, time, pathlib, urllib.request, urllib.parse
from datetime import datetime, timedelta
try:
    from zoneinfo import ZoneInfo
    IL = ZoneInfo("Asia/Jerusalem")
except Exception:                                  # פייתון ישן / בלי tzdata
    IL = None

DATA = pathlib.Path("/opt/zovex-bot/data")
# נכתב *מחוץ* לתיקיית האתר בכוונה: פריסת אתר מריצה
#     find /opt/zovex-site -mindepth 1 -delete
# ולכן קובץ שיושב שם נמחק בכל פריסה, ו-nginx מתחיל להחזיר את index.html
# במקום הלוח (נתפס בפועל). כאן הוא שורד פריסות; nginx מגיש אותו דרך
#     location = /epg.json { alias /opt/zovex-bot/data/epg.json; }
OUT = DATA / "epg.json"

# בנוסף לקובץ המלא, כותבים קובץ קטן לכל ערוץ. הדף של ערוץ בודד צריך ~19KB
# ומשך עד היום 1.77MB — פי 95 — כי הכל ישב בקובץ אחד. בסלולר איטי זה כעשר
# שניות שבהן הלוח פשוט לא מוצג, וזה נראה בדיוק כמו ערוץ בלי לוח.
# הקובץ המלא נשאר לתאימות (האפליקציה ולקוחות ישנים עדיין מושכים אותו).
OUT_DIR = DATA / "epg"

# ── מיפוי: slug שלנו → (מקור, מזהה) ─────────────────────────────────────
# 'w' = קוד וואלה ; 'i' = מזהה isramedia ; 'h' = מזהה ערוץ ב-HOT ;
# 'y' = מזהה ערוץ בתצלום של yes.
#
# אפשר לתת *רשימה* של מקורות במקום אחד. הראשון שיש לו תוכניות שעוד לא
# הסתיימו הוא הראשי, והשאר *ממלאים את החורים בו* ולא מחליפים אותו — ראה
# _fill_gaps. כך הכותרות המפורטות של yes נשמרות בשעות שיש לו נתונים, ו-HOT
# מכסה את השעות שאין (היממה של yes מתחילה ב-06:00), וגם תופס לגמרי כשהתצלום
# מתיישן — הכל בלי שנגע בכלום.
#
# ערוץ שאינו כאן — אין לו לוח לינארי (VOD / סרטים רצופים / ניש) ופשוט לא
# יוצג לו לוח.
#
# שלושת הערוצים היחידים מ-105 שאין להם מיפוי, ומה נבדק עבורם:
#   hot-hbo (HOT HBO)      · cellcom-kids (סלקום קידס) · Hfc (UFC)
# וואלה: 188 ערוצים, אפס התאמות — 19 ערוצי HOT יש שם אבל HBO אינו ביניהם,
# ואין שם אף ערוץ של סלקום ואף ערוץ לחימה.
# FreeTV: 71 ערוצים, אפס התאמות.
# yes: 172 ערוצים בתצלום, שתי התאמות — ושתיהן ערוצים שכבר ממופים כאן
#      (CH19 "Kids Stars Channel" = ערוץ הכוכבים, YSA4 = yes Movies Kids).
#      כלומר אין ב-yes ערוץ HBO, ערוץ של סלקום או ערוץ לחימה.
# HOT: 208 ערוצים, 41,326 תוכניות ליומיים — אבל **אפס שמות ערוצים**. התשובה
#      מכילה programsDetails בלבד, וכל תוכנית נושאת channelID בלי שם. לכן
#      חיפוש לפי שם ערוץ ב-HOT חסר טעם מעצם בנייתו, וזיהוי נעשה לפי תוכן
#      (--hot-hunt ב-fix_channel_meta.py, להריץ מהשרת).
#
# מה שנסגר סופית מבין השלושה:
#   Hfc (UFC) — אין ערוץ UFC. ההצלבה מול כל 208 ערוצי HOT נתנה מקסימום
#     5% (2 מתוך 43 תוכניות), כלומר ערוץ ספורט כללי ששידר UFC פעמיים ולא
#     ערוץ UFC. ביחד עם אפס התאמות בוואלה, ב-yes וב-FreeTV — אין מקור.
#   cellcom-kids (סלקום קידס) — ערוץ בלעדי לסלקום, ואף אחד מארבעת המקורות
#     אינו מכסה את הלוח של סלקום. מה שכן יש לנו — cellcom1 — אינו ערוץ
#     של סלקום אלא "ערוץ הקולנוע הישראלי" שסלקום מעבירה, ולכן הוא ממופה
#     דרך וואלה 3678. לסלקום קידס אין מקבילה כזו. אין מקור.
#   hot-hbo (HOT HBO) — **טרם נסגר.** חתימת התוכן שכתבתי ל-HBO החזירה 0
#     מתוך 41,326 תוכניות, וזו עדות על החתימה ולא על הערוץ: היא מניחה
#     שידעתי אילו סדרות משודרות שם. HOT HBO הוא ערוץ של HOT ולכן אמור
#     להיות בלוח של HOT. הבדיקה שאינה מניחה כלום:
#         python3 fix_channel_meta.py --hot-fingerprint --unmapped --days 1
#     מדפיס לכל אחד מ-208 הערוצים את הכותרות שחוזרות בו, ומזהים בעין.
#     עד שיימצא מזהה — אין להמציא לו קוד.
MAP = {
    # חדשות וערוצים
    "mako12": ("w", 3819), "reshet13": ("w", 3826), "kan11": ("w", 3787),
    "makan-33": ("w", 3789), "channel9": ("w", 3714),
    "channel-24": ("i", 24), "c14": ("i", 14),
    # yes
    "yes-drama": ("w", 3045), "yes-comedy": ("w", 3555), "yes-action": ("w", 3046),
    "yes-doco": ("w", 301),
    # HOT
    "hot-comedy": ("w", 3727), "HOT3": ("w", 353), "HOTGOLD": ("w", 3587),
    "Hotbod": ("w", 349), "hot-zone": ("w", 3579),
    # היה ממופה לוואלה 3585, שהיא קוראת לו "HOT DRAMA HD" — אבל הצלבה מול
    # 208 ערוצי HOT הראתה שהקוד הזה הוא בעצם **HOT cinema 4** (92% התאמה),
    # כלומר הערוץ הציג לוח של ערוץ סרטים אחר. הזוהה מהזרם: בפריים נראתה
    # קבוצת טיפול עם יומני לחץ, ובאותה דקה HOT DRAMA שידר "קוד שרוף 2"
    # שתקצירו אומר "גורדון מתקשה להשלים עם נחיצות הטיפולים הפסיכולוגיים".
    "hot-drama": ("h", "215"),
    # "HOT סדרות" הוא HOT DRAMA פעם שנייה אצלנו. הלוגו על המסך גנרי ("HOT
    # HD") ולא מזהה ערוץ, אז זוהה בתזמון: נחזה שהערוץ יחליף תוכנית ב-12:38,
    # הוא החליף, והתוכן שנכנס היה חדר ישיבות עם תצלומי אסדות נפט — בעוד
    # ש-HOT DRAMA שידר אז "קוד שרוף 2", שדמויותיו ג'ו/קמרון/גורדון וחברת
    # וסטגרופ אנרג'י. ששת המועמדים האחרים שידרו סיטקום, טלנובלה, מחווה
    # תיאטרלית, תוכנית אירוח, קומדיה בריטית ומותחן אמריקאי.
    # מקור: HOT בלבד. וואלה קוראת לקוד 3585 "HOT DRAMA HD", אבל ההצלבה
    # נתנה 0 מתוך 14 — הקוד הזה משדר סרטים בזמן ש-HOT DRAMA משדר סדרות.
    # רשימת ה-HOT של וואלה מיושנת (יש בה ערוצים שכבר לא קיימים), ולכן
    # אסור להסתמך עליה כאן. ראה גם ההערה ב-hot-drama.
    "Hotspo": ("h", "215"),
    # ספורט
    "One1": ("w", 3550), "One2": ("w", 4259),
    "sport-1": ("w", 3540), "sport-2": ("i", 91), "sport-3": ("i", 14950),
    # ספורט 5: הקוד הקודם (521) נעלם מרשימת הערוצים של וואלה, ולכן הלוח
    # של הערוץ יצא ריק — 0 תוכניות ב-epg.json, בלי שום שגיאה. 289 הוא
    # "ערוץ הספורט", והזיהוי נעשה לפי התוכן: חדשות הספורט, יציע העיתונות
    # ו-NFL הן התוכניות של ספורט 5, לא של ערוץ ספורט אחר.
    "sport-4": ("i", 14951), "sport5": ("w", 289), "5gold": ("w", 66),
    "5STARS": ("w", 4271), "eurosport-2": ("w", 3536),
    # ספורט 5 פלוס וספורט 5 מקס — לא היה להם מיפוי כאן מעולם, ולכן לא היה
    # להם לוח (404 על /epg/5plus.json ועל /epg/5max.json).
    #
    # המקור הוא FreeTV ולא וואלה, כי שם הערוץ עצמו הוא "SPORT 5 PLUS" ו-
    # "Sport 5 Max" — בלי לנחש איזה קוד שייך למי — והכותרות מפורטות יותר
    # ("יורוליג - פנרבחצ'ה/בולוניה" מול "יורוליג" בוואלה), עם יומיים קדימה
    # במקום יום.
    #
    # אזהרה על שיטת הבדיקה: הצלבה לפי *שעות התחלה בלבד* אינה תקפה כאן.
    # היא נתנה ל"ערוץ 24 צרפת" 100% התאמה לוואלה 204 ול-95% לוואלה 66,
    # פשוט כי יש לו תוכניות בכל חצי שעה עגולה. ההצלבה למטה היא לפי *שם
    # התוכנית וגם השעה* (±15 דק', אחרי נירמול: חיתוך אחרי " - ", הסרת
    # "(ש.ח.)" ופיסוק) — ושם כל ערוץ שאינו הנכון יוצא 0%.
    #
    #   וואלה 66 "5GOLD"  → SPORT 5 GOLD 75% · כל השאר 0%   (בקרה, עבר)
    #   וואלה 4662 "5MAX" → Sport 5 Max  77% · הבא בתור 8%  (מאומת)
    #   וואלה 204 "ספורט 5+" → SPORT 5 PLUS 21%, וגם Sport 5 Live 21%
    #
    # לכן ל-5max מצורפת וואלה 4662 כמילוי חורים — הוכח שזה אותו ערוץ.
    # ל-5plus **לא** מצורפת וואלה 204: 21% אינו אימות, ואם 204 הוא בעצם
    # ערוץ אחר היא תזליג לשם תוכניות שגויות. FreeTV לבד, ובכוונה.
    "5plus": ("f", 3357261),                   # FreeTV SPORT 5 PLUS
    "5max": [("f", 6934006), ("w", 4662)],     # FreeTV Sport 5 Max + וואלה 5MAX
    # ספורט 5 לייב. שני קודים בוואלה לאותו ערוץ: 3600 "5LIVE HD" ו-322
    # "5+ LIVE" — השם הישן, לפני שינוי המותג ב-2013. הלוחות שלהם יצאו
    # זהים תו-בתו בבדיקה, ולכן השני כאן רק כרשת ביטחון אם קוד אחד ייעלם.
    # הזיהוי של הערוץ אצל הספק (12255) נעשה **לפי התוכן ולא לפי הלוגו**:
    # ב-06/09 20:11 הלוח אמר "הפועל רעננה נגד הפועל כפר סבא, ליגה לאומית",
    # ובפריים מהזרם נראה בדיוק לוח התוצאות הזה. הפינה עצמה אינה מזהה —
    # 12255 ו-2341 הציגו באותו רגע תג "5 ישיר" זהה לחלוטין.
    "5LIVE": [("w", 3600), ("w", 322)],
    # ילדים
    # ניקלודיאון: לוואלה שני קודים לאותו ערוץ. 517 מפסיק ב-05:52 והערוץ
    # מתרוקן לשארית היום; 94 מכסה יממה שלמה וגם נותן מספרי פרקים. אומת
    # שזה אותו ערוץ — אותן שעות התחלה בדיוק, אותם פרקים. HOT ממלא חורים.
    "nickelodeon": [("w", 94), ("h", "144")],
    "teen-nick": ("w", 3724), "nick-jr": ("w", 3639),
    "junior": ("w", 188), "disney-junior": ("w", 3672), "Disney": ("w", 3064),
    "baby": ("w", 3158), "lolly": ("w", 350), "hop": ("w", 212),
    # דוקו ולייף-סטייל
    "discovery": ("w", 3661), "natgeo": ("w", 149), "natgeo-wild": ("w", 3051),
    "history": ("w", 207), "food-network-hd": ("w", 543), "health": ("w", 544),
    "good-life": ("w", 198), "yam-tichoni": ("w", 3766), "e-channel": ("w", 334),
    "zoom-tv": ("w", 3635),
    # סרטים ובידור
    "cellcom1": ("w", 3678), "bollywood": ("w", 3175),
    "bait-plus": ("w", 504),
    # דרמות טורקיות / ויוה
    "viva-istanbul": ("w", 208), "viva-vintage": ("w", 4358),
    "viva-telenovelas": ("w", 3588), "viva-premium": ("w", 4433),

    # ── yes עם HOT מתחתיו ──────────────────────────────────────────────
    # שני המקורות אומתו זה מול זה: הושוו שמות התוכניות באותן שעות, וההתאמה
    # יצאה 78%–100% בכל אחד מאלה (רובם 100%), כלומר זה ודאי אותו ערוץ ולא
    # דמיון שמות. yes ראשון כי הכותרות שלו מפורטות יותר ("החתן - פרק 35"
    # מול "החתן" ב-HOT); HOT נכנס לבד כשהתצלום מתיישן.
    "Dramottorki": [("y", "CH70"), ("h", "551")],
    "Torki2": [("y", "CH80"), ("h", "615")],
    "turkish-drama-3": [("y", "CH77"), ("h", "655")],
    "turkish-plus": [("y", "PT60"), ("h", "333")],
    "turkish-plus-2": [("y", "TV20"), ("h", "038")],
    "turkish-plus-3": [("y", "CH75"), ("h", "584")],
    "indian-drama-1": [("y", "CN19"), ("h", "698")],
    "indian-drama-2": [("y", "CN20"), ("h", "699")],
    "spanish-drama-1": [("y", "CN30"), ("h", "673")],
    "spanish-drama-2": [("y", "CN31"), ("h", "730")],
    "star-channel": [("y", "CH19"), ("h", "600")],
    "knesset": [("y", "TV89"), ("h", "788")],
    "channel-98": [("y", "TV43"), ("h", "086")],
    "i24": [("y", "CN28"), ("h", "702")],
    "kaneducation": [("y", "CH57"), ("h", "484")],
    "Oneedge": [("y", "CHN3"), ("h", "642")],
    # ספורט 6: אותו ערוץ, אבל HOT מתאר גס ("ל. איטלקית") איפה ש-yes נותן
    # את המשחק עצמו ("יובנטוס - פארמה"). לכן HOT רק כרשת ביטחון.
    "Sport6": [("y", "CN48"), ("h", "154")],

    # ── yes בלבד ───────────────────────────────────────────────────────
    # אין להם מקביל ברשימת הערוצים של HOT.
    "yes-movies-action": ("y", "YSA2"), "yes-movies-comedy-fhd": ("y", "YSA3"),
    "yes-movies-drama-fhd": ("y", "YSA1"), "yes-movies-kids-fhd": ("y", "YSA4"),
    "yes-israeli": ("y", "YSAU"), "wiz": ("y", "CH13"),

    # ── מקור HOT ('h') ─────────────────────────────────────────────────
    # קריוקי היה ממופה בטעות ל-Music IL של yes (0% התאמה בהצלבה) — כאן
    # הוא מקבל את ערוץ הקריוקי האמיתי.
    "karaoke": ("h", "761"),
    # ערוצי HOT שלא היה להם לוח בשום מקור אחר.
    "HOT8": ("h", "286"),
    "Hotcinema": ("h", "129"), "Hotcinema2": ("h", "130"),
    "Hotcinema3": ("h", "131"), "Hotcinema4": ("h", "228"),
    # "HOT ריל" ו-"HOT Real" הם אותו ערוץ אצלנו פעמיים.
    "hot-real": ("h", "555"), "Hotril": ("h", "555"),
    # "הוט משפחה גיבוי" הוא גיבוי של אותו ערוץ.
    "hotfrns": ("h", "606"), "hot-family-backup": ("h", "606"),

    # ── מקור FreeTV ('f') ──────────────────────────────────────────────
    # רובם התאמת שם מדויקת. שלושה נשאו שם חלקי ("FREE TV דרמה", "קומדיה",
    # "סרטים") ול-FreeTV יש גם ערוץ סרטים וגם ערוץ סדרות באותו ז'אנר, אז
    # השם לבדו לא הכריע. הם זוהו מהזרם עצמו: נמשך מקטע וידאו חי מכל אחד
    # וחולץ ממנו פריים, והלוגו בפינה אמר בדיוק איזה ערוץ זה. ראה למטה.
    "free-doco": ("f", 3611642),          # FreeTV דוקו
    "Freetvfod": ("f", 3611644),          # FreeTV אוכל
    "Freetvlffs": ("f", 3611643),         # FreeTV לייף סטייל
    "Freetvfrins": ("f", 4810483),        # FreeTV סרטים משפחה
    "Freetvkomdia2": ("f", 7313885),      # FreeTV סדרות קומדיה 2
    "Freetvisral": ("f", 3479997),        # FreeTV סרטים ישראלי
    "Fretv10": ("f", 3540298),            # FreeTV גלובל
    "Freetv9": ("f", 3579248),            # FreeTV סרטים אימה
    "Freetv2": ("f", 3579249),            # FreeTV סרטים רומנטי
    # שלושת אלה זוהו מהלוגו שעל המסך בזרם החי:
    "Freetv6": ("f", 3598043),            # לוגו "קומדיה free TV", שידר סברי מרנן → סדרות קומדיה
    "Freetv5": ("f", 3579247),            # לוגו "free TV MOVIES · DRAMA"
    "Freetvmovis": ("f", 3479998),        # לוגו "free TV MOVIES · ACTION", שידר "12 לוחמים"
}

# הלוח של yes נאסף מהדפדפן ונשמר כאן. ראה yes_harvest.js.
YES_FILE = DATA / "yes-epg.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def _post_json(url, payload, headers=None, timeout=90):
    body = json.dumps(payload).encode()
    h = {"User-Agent": UA, "Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def _il_epoch(s):
    """'2026-08-27 00:50:00' (שעון ישראל) → epoch שניות UTC."""
    dt = datetime.strptime(s.strip(), "%Y-%m-%d %H:%M:%S")
    if IL:
        return int(dt.replace(tzinfo=IL).timestamp())
    return int(dt.timestamp())                     # fallback: הנחת שעון-מקומי=IL

# ── וואלה ────────────────────────────────────────────────────────────────
def fetch_walla():
    """מחזיר {code: [ {start,end,title,desc}... ]} לשני הספקים."""
    out = {}
    for prov in (3, 2):                            # 3=yes, 2=hot
        try:
            raw = _get(f"https://dal.walla.co.il/tv/list?provider={prov}",
                       headers={"User-Agent": UA,
                                "Referer": "https://tv-guide.walla.co.il/"})
            data = json.loads(raw).get("data", [])
        except Exception as e:
            print(f"  ⚠ וואלה provider={prov} נכשל: {e}", file=sys.stderr); continue
        for ch in data:
            code = ch.get("channel_code")
            progs = []
            for p in (ch.get("schedule") or []):
                try:
                    progs.append({
                        "start": _il_epoch(p["start_time"]),
                        "end":   _il_epoch(p["end_time"]),
                        "title": (p.get("title_name") or "").strip(),
                        "desc":  (p.get("synopsis") or "").strip(),
                    })
                except Exception:
                    continue
            if code is not None:
                out[code] = progs
    return out

# ── isramedia ────────────────────────────────────────────────────────────
_ISRA_ROW = re.compile(
    r'<time[^>]*datetime="([^"]+)"[^>]*>\s*(\d{2}:\d{2})\s*</time>'   # זמן מוחלט
    r'.*?tvguideshowname[^>]*>([^<]+)<',                              # שם התוכנית
    re.S)

def _iso_epoch(s):
    # '2026-08-27T03:10:00+03:00' → epoch
    try:
        return int(datetime.fromisoformat(s).timestamp())
    except Exception:
        return None

def fetch_isra(cid):
    path = urllib.parse.quote(f"/לוח-שידורים/{cid}/x")
    try:
        raw = _get(f"https://www.isramedia.net{path}").decode("windows-1255", "replace")
    except Exception as e:
        print(f"  ⚠ isramedia {cid} נכשל: {e}", file=sys.stderr); return []
    rows = []
    for dt, _disp, name in _ISRA_ROW.findall(raw):
        ep = _iso_epoch(dt)
        if ep:
            rows.append({"start": ep, "title": name.strip(), "desc": ""})
    rows.sort(key=lambda r: r["start"])
    for i, r in enumerate(rows):                    # end = תחילת הבא
        r["end"] = rows[i + 1]["start"] if i + 1 < len(rows) else r["start"] + 3600
    return rows

# ── HOT ──────────────────────────────────────────────────────────────────
HOT_API = ("https://www.hot.net.il/HotCmsApiFront/api/"
           "ProgramsSchedual/GetProgramsSchedual")
HOT_DAYS = 2

def fetch_hot(want=None):
    """מחזיר {channelID: [ {start,end,title,desc}... ]} מהלוח של HOT.

    בקשה אחת ליום מחזירה את *כל* הערוצים (כ-20,000 תוכניות, 9.5MB), ולכן
    מסננים מיד ל-want כדי לא להחזיק את הכל בזיכרון. הזמנים שם הם שעון
    ישראל בפורמט '2026/08/30 03:00:00'.
    """
    out = {}
    today = (datetime.now(IL) if IL else datetime.now()).date()
    # מתחילים מאתמול: HOT מחזיר בדיוק את יממת התאריך המבוקש, ולכן תוכנית
    # שהתחילה אמש ורצה עכשיו (סרט שהתחיל ב-01:30, למשל) פשוט לא תופיע
    # בבקשה של היום — והערוץ ייראה בלי "עכשיו משודר" עד הבוקר.
    for i in range(-1, HOT_DAYS):
        day = (today + timedelta(days=i)).strftime("%Y/%m/%d")
        try:
            res = _post_json(HOT_API,
                             {"ProgramsStartDateTime": f"{day} 00:00:00",
                              "ProgramsEndDateTime":   f"{day} 23:59:59"},
                             headers={"Referer": "https://www.hot.net.il/heb/tv/tvguide/"})
        except Exception as e:
            print(f"  ⚠ HOT {day} נכשל: {e}", file=sys.stderr); continue
        for p in ((res.get("data") or {}).get("programsDetails") or []):
            cid = p.get("channelID")
            if want and cid not in want:
                continue
            try:
                out.setdefault(cid, []).append({
                    "start": _il_epoch(p["programStartTime"].replace("/", "-")),
                    "end":   _il_epoch(p["programEndTime"].replace("/", "-")),
                    "title": (p.get("programTitle") or "").strip(),
                    "desc":  (p.get("synopsis") or "").strip(),
                })
            except Exception:
                continue
    for cid, progs in out.items():
        seen, uniq = set(), []
        for p in sorted(progs, key=lambda x: x["start"]):
            k = (p["start"], p["title"])
            if k not in seen:
                seen.add(k); uniq.append(p)
        out[cid] = uniq
    return out

# ── FreeTV ───────────────────────────────────────────────────────────────
# האתר השיווקי freetv.co.il הוא וורדפרס בלי נתונים, אבל אפליקציית הצפייה
# ב-web.freetv.tv רצה על פלטפורמת RedGalaxy וחושפת API פתוח בלי הרשמה
# ובלי חסימה גיאוגרפית. הפרמטרים נלקחו מקוד האפליקציה עצמו:
#   platform=BROWSER חובה (בלעדיו PLATFORM_UNDEFINED)
#   since/till בפורמט 'YYYY-MM-DDTHH:mm+0300' (DATETIME_HOUR_MINUTE_DETAILED)
#   liveId[] חוזר לכל ערוץ — אפשר להביא את כולם בבקשה אחת
# מגבלה שנמדדה: חלון של יותר מיממה מוחזר כ-400, ולכן בקשה ליום.
FTV_API = "https://web.freetv.tv/api/products/lives/programmes"
FTV_DAYS = 2

def fetch_freetv(want):
    """מחזיר {liveId: [ {start,end,title,desc}... ]} מהלוח של FreeTV."""
    if not want:
        return {}
    out = {}
    base = (datetime.now(IL) if IL else datetime.now()).replace(
        hour=0, minute=0, second=0, microsecond=0)
    for i in range(FTV_DAYS):
        s, t = base + timedelta(days=i), base + timedelta(days=i + 1)
        q = [("platform", "BROWSER"),
             ("since", s.strftime("%Y-%m-%dT%H:%M%z")),
             ("till",  t.strftime("%Y-%m-%dT%H:%M%z"))]
        q += [("liveId[]", cid) for cid in sorted(want)]
        try:
            raw = _get(FTV_API + "?" + urllib.parse.urlencode(q), timeout=60)
            items = json.loads(raw)
        except Exception as e:
            print(f"  ⚠ FreeTV יום {i} נכשל: {e}", file=sys.stderr); continue
        for p in items:
            cid = (p.get("live") or {}).get("id")
            if cid is None:
                continue
            try:
                out.setdefault(cid, []).append({
                    "start": _iso_epoch(p["since"].replace("Z", "+00:00")),
                    "end":   _iso_epoch(p["till"].replace("Z", "+00:00")),
                    "title": (p.get("title") or "").strip(),
                    "desc":  (p.get("description") or p.get("lead") or "").strip(),
                })
            except Exception:
                continue
    for cid, progs in out.items():
        seen, uniq = set(), []
        for p in sorted(progs, key=lambda x: x["start"] or 0):
            k = (p["start"], p["title"])
            if p["start"] and k not in seen:
                seen.add(k); uniq.append(p)
        out[cid] = uniq
    return out

# ── בנייה ────────────────────────────────────────────────────────────────
def load_yes():
    """קורא את הלוח של yes שנאסף מהדפדפן. מחזיר {channel_id: [תוכניות]}.

    הזמנים שם הם ISO ב-UTC ('2026-08-30T03:00:00Z') — ממירים ל-epoch כמו
    בשאר המקורות, כדי שהלקוח יקבל מבנה אחיד.
    """
    if not YES_FILE.exists():
        return {}
    try:
        raw = json.loads(YES_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  ⚠ קריאת {YES_FILE.name} נכשלה: {e}", file=sys.stderr)
        return {}
    out = {}
    for cid, ch in (raw.get("channels") or {}).items():
        progs = []
        for p in ch.get("programs") or []:
            try:
                s = datetime.fromisoformat(p["start"].replace("Z", "+00:00"))
                e = datetime.fromisoformat(p["end"].replace("Z", "+00:00"))
                progs.append({"start": int(s.timestamp()), "end": int(e.timestamp()),
                              "title": (p.get("title") or "").strip(),
                              "desc": (p.get("desc") or "").strip()})
            except Exception:
                continue
        if progs:
            out[cid] = sorted(progs, key=lambda x: x["start"])
    return out


# ── [epg_fix_dec] תיקון דצמבר 2026 ─────────────────────────────────────────
# נמדד: ל-51 מתוך 102 ערוצים לא היה לוח. שלוש סיבות:
#   • yes — התצלום הידני מ-31/08 התיישן, וה-fallback שלו (HOT) לא מחזיר כלום.
#   • HOT — 0 ערוצים בכל ריצה (12 ערוצים שתלויים רק בו).
#   • וואלה — 16 קודים שכבר לא קיימים בנתונים שלה.
# כאן: מקור חי (FreeTV / קוד וואלה עדכני) ראשון בשרשרת, הישן נשאר אחריו
# כגיבוי. כל התאמה נבדקה מול שם הערוץ אצל המקור.
MAP.update({
    "reshet13":         [("f", 3328044), ("w", 3826)],          # FreeTV ערוץ 13
    "kan11":            [("f", 3370462), ("w", 3787)],          # FreeTV ערוץ 11
    "makan-33":         [("f", 3371021), ("w", 3772)],          # FreeTV מכאן · וואלה ערוץ 33 חדש
    "5gold":            [("f", 3357262), ("w", 321)],           # FreeTV SPORT 5 GOLD · וואלה 5+ GOLD
    "5STARS":           [("f", 3407571), ("w", 4271)],          # FreeTV Sport 5 Stars
    "nickelodeon":      [("w", 517), ("w", 94), ("h", "144")],  # וואלה ניקלודיאון
    "junior":           [("f", 3355714), ("w", 188)],           # FreeTV Junior
    "natgeo":           [("w", 205), ("w", 149)],               # וואלה נ. ג'אוגרפיק
    "viva-telenovelas": [("f", 3509587), ("w", 3588)],          # FreeTV ויוה טלנובלות
    "knesset":          [("f", 3362990), ("y", "TV89"), ("h", "788")],   # FreeTV ערוץ הכנסת
    "i24":              [("f", 4821192), ("y", "CN28"), ("h", "702")],   # FreeTV i24 עברית
    "kaneducation":     [("f", 3370497), ("y", "CH57"), ("h", "484")],   # FreeTV חינוכית
    "Oneedge":          [("f", 3479999), ("y", "CHN3"), ("h", "642")],   # FreeTV One Edge
    "Sport6":           [("w", 3539), ("y", "CN48"), ("h", "154")],      # וואלה ספורט 6 HD
    "hot-drama":        [("w", 343), ("h", "215")],             # וואלה hot drama
    "karaoke":          [("f", 4721323), ("h", "761")],         # FreeTV ערוץ הקריוקי
    "HOT8":             [("w", 3768), ("h", "286")],            # וואלה ערוץ 8 HD
})


# ── [epg_cinema] HOT cinema 1-4 ────────────────────────────────────────────
# HOT חסום מהשרת, ולכן ארבעתם היו ריקים. וואלה מגישה אותם בשמות הישנים
# (gold/action/fun/drama). נבדק ב-24/12/2026 מול לוח HOT Cinema 1-4 ב-XMLTV:
# 12/13, 14/15, 14/15, 13/14 שעות התחלה זהות, וגם שמות הסרטים אותם סרטים.
MAP.update({
    "Hotcinema":  [("w", 3587), ("w", 345), ("h", "129")],
    "Hotcinema2": [("w", 3584), ("w", 339), ("h", "130")],
    "Hotcinema3": [("w", 3586), ("w", 344), ("h", "131")],
    "Hotcinema4": [("w", 3585), ("w", 343), ("h", "228")],
})


# ── [epg_xmltv] לוחות XMLTV ציבוריים מגיטהאב ───────────────────────────────
# yes ו-HOT לא נגישים מהשרת (403 / timeout). פרויקטים פתוחים בגיטהאב מפרסמים
# לוח XMLTV מוכן שמתעדכן כמה פעמים ביום — מורידים קובץ אחד ומשתמשים בו כמקור
# "x". הוא נכנס *אחרון* בשרשרת: רק אם המקורות שלנו ריקים, או למילוי חורים.
XMLTV_URLS = [
    "https://raw.githubusercontent.com/amitu20/il-epg/main/epg.xml.gz",
    "https://raw.githubusercontent.com/YoavR1/hot-family-epg/main/hot_family.xml",
    # מתעדכן כמעט כל לילה, 2-6 ימים קדימה. יש בו ספורט 1-4, yes ו-HOT.
    "https://raw.githubusercontent.com/Niroba21/israel-epg/HEAD/israel_epg.xml",
    # HOT Cinema Family בלבד, ישר מהלוח של HOT.
    "https://raw.githubusercontent.com/Toam111/Israel-EPG/HEAD/hot_epg.xml",
]

XMLTV_ADD = {
    # ממופים שהיו בלי לוח
    "hotfrns": "HOTFamily.il",       "hot-family-backup": "HOTFamily.il",
    "viva-vintage": "tm194",
    "indian-drama-1": "tm79",        "indian-drama-2": "tm90",
    "spanish-drama-1": "tm197",      "spanish-drama-2": "tm198",
    "turkish-drama-3": "tm91",       "Torki2": "tm133",        "Dramottorki": "tm98",
    "cellcom1": "tm33",              # ערוץ הקולנוע הישראלי — לוודא
    # HOT Cinema 1-5 קיימים שם (tm171-175) אבל רק עם כותרות ברוסית — לא נכנס.
    "yes-movies-action": "tm166",    "yes-movies-comedy-fhd": "tm167",
    "yes-movies-drama-fhd": "tm119", "yes-movies-kids-fhd": "tm72",
    "good-life": "tm39",             "yes-israeli": "tm47",
    "sport-1": "tm18",               "nick-jr": "tm204",
    # לא היו ממופים בכלל
    "Channel16": "tm145",            "humorchannel": "tm27",
    "zoomtoon": "tm214",             "Sport5": "tm10",
    "ONEDOCO": "tm160",              "Eurosport1": "tm161",
    "NATIONALGEOGRAPHICWILD": "tm48", "SPORT4K": "tm56",
    "cellcom-kids": "tm189",         # סלקום קידס Movies — לוודא
    "freetvlifestyle": "tm37",       "FreeTvDocu1": "tm20",
}
MAP.update({"freetvlifestyle": ("f", 3611643), "FreeTvDocu1": ("f", 3611642)})
for _slug, _xid in XMLTV_ADD.items():
    _cur = MAP.get(_slug)
    _chain = list(_cur) if isinstance(_cur, list) else ([_cur] if _cur else [])
    MAP[_slug] = _chain + [("x", _xid)]


# ── [epg_niroba] המאגר Niroba21/israel-epg ─────────────────────────────────
# נבדק ב-24/12/2026 מול הלוחות שלנו, לפי שעה *וגם* שם תוכנית: בערוצים
# שיש להם אצלנו מקור אחר ההתאמה היא 77%-100%, ברובם 100%.
XMLTV_MORE = {
    # היו בלי לוח
    "sport-1": "sport1.il", "sport-3": "sport3.il", "sport-4": "sport4.il",
    "nick-jr": "nickjr.il", "yes-israeli": "yesisraeli.il",
    "yes-movies-kids-fhd": "yesmovieskids.il",
    "yes-movies-action": "yesmoviesaction.il",
    "yes-movies-comedy-fhd": "yesmoviescomedy.il",
    "yes-movies-drama-fhd": "yesmoviesdrama.il",
    "yes-comedy": "yestvcomedy.il", "viva-premium": "hotvivapremium.il",
    "natgeo-wild": "natgeowild.il", "NATIONALGEOGRAPHICWILD": "natgeowild.il",
    "Hotril": "hotreal.il", "hot-real": "hotreal.il",
    # גיבוי, וגם ימים קדימה (וואלה נותנת רק את היום)
    "sport-2": "sport2.il", "Hotcinema": "hotcinema1.il",
    "Hotcinema4": "hotcinema4.il", "HOT3": "hot3.il", "hot-zone": "hotzone.il",
    "mako12": "channel12.il", "channel9": "channel9.il", "c14": "channel14.il",
    "kan11": "channel11.il", "makan-33": "kan.il", "i24": "i24newshe.il",
    "One1": "one.il", "One2": "one2.il", "eurosport-2": "eurosport2.il",
    "discovery": "discovery.il", "history": "historychannel.il",
    "natgeo": "natgeohd.il", "Disney": "disneychannel.il", "hop": "hop.il",
    "lolly": "hotluli.il", "nickelodeon": "nickelodeon.il",
    "e-channel": "eentertainment.il", "food-network-hd": "foodchannel.il",
    "bait-plus": "yeshome.il", "yes-doco": "yesdoku.il",
    "yes-drama": "yestvdrama.il", "yes-action": "yestvaction.il",
    "Dramottorki": "hotturkishdrama1.il", "Torki2": "hotturkishdrama2.il",
    "turkish-drama-3": "hotturkishdrama3.il",
}
# ויוה איסטנבול הציג את הלוח של ויוה טלנובלות (וואלה 208, 31 מתוך 31).
# FreeTV "ויוה איסטנבול" תואם 67 מתוך 67 ללוח בשם הזה במאגר XMLTV נפרד.
MAP["viva-istanbul"] = [("f", 3509588), ("x", "tm193"), ("x", "vivaplus.il")]
for _slug, _xid in XMLTV_MORE.items():
    _cur = MAP[_slug]
    MAP[_slug] = (list(_cur) if isinstance(_cur, list) else [_cur]) + [("x", _xid)]


# ── [epg_rubi] המאגר rubi122/epg-mirror ─────────────────────────────────────
# כ-150 ערוצים ישראליים בעברית, מתעדכן כל יום. הקובץ עולמי (45MB דחוס, 330MB
# פתוח), ולכן קוראים אותו בזרימה ושומרים רק את הערוצים שלנו, ומורידים שוב רק
# כשהוא השתנה (ETag). המזהה הוא *שם הערוץ* ולא המספר, כי המספרים עלולים לזוז.
# נבדק ב-24/12/2026: ספורט 6 44/44 שעות, HOT משפחה 30/30, ניק ג'וניור 268/268.
RUBI_URL = "https://raw.githubusercontent.com/rubi122/epg-mirror/HEAD/il.xml.gz"
RUBI_CACHE = DATA / "epg_rubi_cache.json"
RUBI = {
    "Sport6": "IL: Sport 6 HD", "wiz": "IL: Wiz",
    "hotfrns": "IL: HOT Cinema Family HD",
    "hot-family-backup": "IL: HOT Cinema Family HD",
    # גיבוי למי שתלוי במאגר אחד
    "sport-1": "IL: Sport 1 HD", "sport-2": "IL: Sport 2 HD",
    "sport-3": "IL: Sport 3 HD", "sport-4": "IL: Sport 4 HD",
    "nick-jr": "IL: Nick Jr HD", "yes-israeli": "IL: YES Israeli Cinema HD",
    "yes-movies-kids-fhd": "IL: YES Movies Kids HD", "Hotril": "IL: HOT Real HD",
    "Hotcinema": "IL: HOT Cinema 1 HD", "Hotcinema2": "IL: HOT Cinema 2 HD",
    "Hotcinema3": "IL: HOT Cinema 3 HD", "Hotcinema4": "IL: HOT Cinema 4 HD",
    "Disney": "IL: Disney Channel HD", "Channel16": "IL: Channel 16 HD",
}
for _slug in ("hotfrns", "hot-family-backup"):
    MAP[_slug] = MAP[_slug] + [("x", "cinema-family-HOT")]
for _slug, _name in RUBI.items():
    _cur = MAP[_slug]
    MAP[_slug] = (list(_cur) if isinstance(_cur, list) else [_cur]) + [("r", _name)]


def fetch_rubi(want):
    """מחזיר {שם ערוץ: [תוכניות]}. אם ההורדה נכשלת, מה ששמור מהפעם הקודמת."""
    import gzip, html
    want = set(want)
    old = {}
    try:
        old = json.loads(RUBI_CACHE.read_text(encoding="utf-8"))
    except Exception:
        pass
    have = old.get("channels") or {}
    head = {"User-Agent": UA}
    if old.get("etag") and set(old.get("want") or []) == want:
        head["If-None-Match"] = old["etag"]
    chan = re.compile(r'<channel id="([^"]+)"')
    name = re.compile(r"<display-name[^>]*>([^<]*)<")
    prog = re.compile(r"<programme\b[^>]*>")
    attr = re.compile(r'(channel|start|stop)="([^"]+)"')
    text = re.compile(r"<(title|desc)\b[^>]*>(.*?)</\1>", re.S)
    ids, out, cid, cur, buf = {}, {}, None, None, []
    stamp = lambda v: int(datetime.strptime(v, "%Y%m%d%H%M%S %z").timestamp())
    try:
        req = urllib.request.Request(RUBI_URL, headers=head)
        with urllib.request.urlopen(req, timeout=60) as resp:
            etag = resp.headers.get("ETag") or ""
            for raw in gzip.GzipFile(fileobj=resp):
                if cur is None and b"<programme" not in raw:
                    if b"<channel " in raw or b"<display-name" in raw:
                        ln = raw.decode("utf-8", "replace")
                        m = chan.search(ln)
                        if m:
                            cid = m.group(1)
                        for n in name.findall(ln):
                            n = html.unescape(n).strip()
                            if n in want:
                                ids[cid] = n
                    continue
                ln = raw.decode("utf-8", "replace")
                if cur is None:
                    m = prog.search(ln)
                    a = dict(attr.findall(m.group(0))) if m else {}
                    if a.get("channel") not in ids:
                        continue
                    cur, buf = a, []
                buf.append(ln)
                if "</programme>" in ln:
                    t = {k: html.unescape(v).strip() for k, v in text.findall("".join(buf))}
                    try:
                        if t.get("title"):
                            out.setdefault(ids[cur["channel"]], []).append({
                                "start": stamp(cur["start"]), "end": stamp(cur["stop"]),
                                "title": t["title"], "desc": t.get("desc", "")})
                    except Exception:
                        pass
                    cur = None
    except urllib.error.HTTPError as e:
        if e.code != 304:
            print(f"  ⚠ rubi122 נכשל: {e}", file=sys.stderr)
        return have
    except Exception as e:
        print(f"  ⚠ rubi122 נכשל: {e}", file=sys.stderr)
        return have
    if not out:
        return have
    for progs in out.values():
        progs.sort(key=lambda x: x["start"])
    try:
        tmp = RUBI_CACHE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"etag": etag, "want": sorted(want), "channels": out},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(RUBI_CACHE)
    except Exception as e:
        print(f"  ⚠ שמירת {RUBI_CACHE.name} נכשלה: {e}", file=sys.stderr)
    return out


# ── [epg_cinema5] HOT cinema 5 מהסקריפט שלנו ──────────────────────────────
# davidggjg/Hot5 מושך את הלוח כל 6 שעות: {"days":[{"date","programmes":[...]}]},
# עם שעות בלי תאריך. נבדק ב-24/12/2026 מול HOT Cinema 5 ב-XMLTV הרוסי.
CINEMA5_URL = "https://raw.githubusercontent.com/davidggjg/Hot5/HEAD/cinema5.json"
MAP["HOTcinema5"] = ("c", "cinema5")


def parse_days(doc):
    """ממיר לוח עם שעות מקומיות ל-epoch. חצות מזוהה כשהשעה קופצת אחורה."""
    out = {}
    for day in doc.get("days") or []:
        try:
            base = datetime.strptime(day["date"], "%Y-%m-%d")
        except Exception:
            continue
        rows = []
        for p in day.get("programmes") or []:
            try:
                hh, mm = map(int, p["start"].split(":"))
            except Exception:
                continue
            if (p.get("title") or "").strip():
                rows.append((hh * 60 + mm, p.get("end"), p["title"].strip(),
                             (p.get("desc") or "").strip()))
        # שורה ראשונה שמאוחרת מהשנייה היא הסרט שהתחיל אתמול בלילה
        shift = -1 if len(rows) > 2 and rows[0][0] > rows[1][0] else 0
        prev = None
        for i, (mins, end, title, desc) in enumerate(rows):
            if prev is not None and mins < prev:
                shift += 1
            prev = mins
            at = lambda d, m: _il_epoch((base + timedelta(days=d, minutes=m))
                                        .strftime("%Y-%m-%d %H:%M:%S"))
            start, stop = at(shift, mins), None
            if end:
                try:
                    eh, em = map(int, end.split(":"))
                    em += eh * 60
                    stop = at(shift + (em <= mins), em)
                except Exception:
                    pass
            out[start] = {"start": start, "end": stop, "title": title, "desc": desc}
    progs = [out[k] for k in sorted(out)]
    for i, p in enumerate(progs):
        nxt = progs[i + 1]["start"] if i + 1 < len(progs) else None
        if not p["end"]:                # הסוף חסר: עד הבאה, ולא יותר מ-3 שעות
            p["end"] = min(nxt or p["start"] + 7200, p["start"] + 10800)
        elif nxt and p["end"] > nxt:
            p["end"] = nxt
    return progs


def fetch_cinema5():
    try:
        return parse_days(json.loads(_get(CINEMA5_URL).decode("utf-8")))
    except Exception as e:
        print(f"  ⚠ cinema5 נכשל: {e}", file=sys.stderr)
        return []


def fetch_xmltv():
    """מוריד את קבצי ה-XMLTV ומחזיר {channel_id: [תוכניות]}."""
    import gzip, xml.etree.ElementTree as ET
    out = {}
    for url in XMLTV_URLS:
        try:
            raw = _get(url, timeout=60)
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            root = ET.fromstring(raw)
        except Exception as e:
            print(f"  ⚠ XMLTV {url.split('/')[3]} נכשל: {e}", file=sys.stderr)
            continue
        for p in root.iter("programme"):
            try:
                s = int(datetime.strptime(p.get("start"), "%Y%m%d%H%M%S %z").timestamp())
                e = int(datetime.strptime(p.get("stop"), "%Y%m%d%H%M%S %z").timestamp())
            except Exception:
                continue
            out.setdefault(p.get("channel"), []).append({
                "start": s, "end": e,
                "title": (p.findtext("title") or "").strip(),
                "desc": (p.findtext("desc") or "").strip()})
    for cid in out:
        out[cid].sort(key=lambda x: x["start"])
    return out


NAMES = {"w": "walla", "i": "isramedia", "y": "yes", "h": "hot", "f": "freetv", "x": "xmltv", "r": "xmltv", "c": "hot"}

def _fresh(progs):
    """יש כאן לוח שימושי? כלומר תוכנית אחת לפחות שעוד לא הסתיימה.

    לא מספיק לשאול 'יש תוכניות' — תצלום yes ממשיך להחזיר תוכניות גם אחרי
    שהתיישן, כולן בעבר. במצב כזה הערוץ ייראה ריק למשתמש, ולכן צריך ליפול
    למקור הבא ולא להיתקע על הראשון.
    """
    now = time.time()
    return any(p.get("end", 0) > now for p in progs)


def _fill_gaps(base, extra):
    """מוסיף מ-extra רק תוכניות שלא חופפות לשום תוכנית ב-base.

    למה לא פשוט לבחור מקור אחד: היממה של yes מתחילה ב-06:00, ולכן בין חצות
    לשש אין לו שום תוכנית — 23 ערוצים הופיעו בלי "עכשיו משודר" כל לילה. אבל
    yes *כן* מלא בהמשך היום, אז בדיקת "יש נתונים" לא מזהה את החור והגיבוי
    לא נכנס. מיזוג פותר את שניהם: הכותרות המפורטות של yes נשארות בשעות שיש
    לו, ו-HOT ממלא בדיוק את השעות שאין.
    """
    if not extra:
        return base
    spans = [(p["start"], p["end"]) for p in base]
    added = [p for p in extra
             if not any(p["start"] < be and p["end"] > bs for bs, be in spans)]
    if not added:
        return base
    return sorted(base + added, key=lambda p: p["start"])


def build():
    walla = fetch_walla()
    yes = load_yes()
    # מושכים מכל מקור רק את הערוצים שבאמת ממופים אליו
    def ids(letter):
        return {cid for v in MAP.values()
                for src, cid in (v if isinstance(v, list) else [v]) if src == letter}
    w_hot, w_ftv = ids("h"), ids("f")
    hot = fetch_hot(w_hot)
    ftv = fetch_freetv(w_ftv)
    w_x = ids("x")
    xm = fetch_xmltv() if w_x else {}
    rubi = fetch_rubi(ids("r"))
    cinema5 = fetch_cinema5()
    print(f"וואלה: {len(walla)} · yes: {len(yes)} · HOT: {len(hot)}/{len(w_hot)} · "
          f"FreeTV: {len(ftv)}/{len(w_ftv)} · XMLTV: {len(w_x & set(xm))}/{len(w_x)} · rubi122: {len(rubi)}/{len(ids('r'))} ערוצים",
          file=sys.stderr)

    channels, hits, empty, fell, filled = {}, {k: 0 for k in NAMES}, 0, 0, 0
    isra_cache = {}

    def get(src, cid):
        if src == "w":
            return walla.get(cid, [])
        if src == "y":
            return yes.get(cid, [])
        if src == "h":
            return hot.get(cid, [])
        if src == "f":
            return ftv.get(cid, [])
        if src == "x":
            return xm.get(cid, [])
        if src == "c":
            return cinema5
        if src == "r":
            return rubi.get(cid, [])
        if cid not in isra_cache:
            isra_cache[cid] = fetch_isra(cid)
        return isra_cache[cid]

    for slug, val in MAP.items():
        chain = [(src, get(src, cid))
                 for src, cid in (val if isinstance(val, list) else [val])]
        # הראשון עם לוח שימושי הוא המקור הראשי; השאר רק ממלאים את החורים בו.
        main = next((i for i, (_, p) in enumerate(chain) if _fresh(p)), 0)
        used, progs = chain[main][0], list(chain[main][1])
        if main:
            fell += 1
        for i, (_, p) in enumerate(chain):
            if i != main:
                before = len(progs)
                progs = _fill_gaps(progs, p)
                if len(progs) > before:
                    filled += 1
        if _fresh(progs):
            hits[used] += 1
        else:
            empty += 1
        channels[slug] = {"source": NAMES[used], "programs": progs}
    doc = {"generated": int(time.time()), "channels": channels}
    return doc, (hits, empty, fell, filled)

MERGE_KEEP_HOURS = 8      # כמה אחורה שומרים תוכניות שהסתיימו


def merge_previous(doc):
    """ממזג את הבנייה הקודמת לתוך החדשה.

    וואלה מגישה את לוח *היום*, והתוכנית הראשונה מתחילה אחרי חצות (נמדד:
    00:06 בערוץ ויוה, 01:10 בספורט 1). לכן מיד אחרי חצות התוכנית שרצה
    בפועל — זו שהתחילה אתמול — כבר לא נמצאת בנתונים, ו"עכשיו" יוצא ריק
    לשעה ויותר. מיזוג עם הקובץ הקודם סוגר את החור בלי אף בקשה נוספת.
    """
    if not OUT.exists():
        return doc
    try:
        old = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        return doc
    cutoff = time.time() - MERGE_KEEP_HOURS * 3600
    for slug, ch in doc["channels"].items():
        prev = (old.get("channels", {}).get(slug) or {}).get("programs") or []
        if not prev:
            continue
        # רק מה שנכנס לחור. תוכנית ישנה שחופפת לחדשה היא אותה תוכנית בכותרת
        # או בשעה שהשתנו, וצירוף שלה הציג את אותה שעה פעמיים. חפיפה של עד
        # 5 דקות מותרת, ואז הסוף או ההתחלה נחתכים.
        extra = []
        for p in prev:
            if p.get("end", 0) <= cutoff:
                continue
            hit = [q for q in ch["programs"]
                   if p["start"] < q["end"] and p["end"] > q["start"]]
            if any(min(p["end"], q["end"]) - max(p["start"], q["start"]) > 300
                   or p["start"] == q["start"] for q in hit):
                continue
            p = dict(p)
            for q in hit:
                if q["start"] > p["start"]:
                    p["end"] = min(p["end"], q["start"])
                else:
                    p["start"] = max(p["start"], q["end"])
            if p["end"] > p["start"]:
                extra.append(p)
        if extra:
            ch["programs"] = sorted(ch["programs"] + extra, key=lambda p: p["start"])
    return doc


_SAFE = re.compile(r"[^A-Za-z0-9._%-]")


def write_per_channel(doc):
    """כותב קובץ קטן לכל ערוץ תחת DATA/epg/<slug>.json.

    ה-slug מגיע מהתוכן שלנו ויכול להכיל כל תו; מסננים כדי שלא ייווצר נתיב
    מחוץ לתיקייה. ערוץ שה-slug שלו לא שורד את הסינון פשוט לא מקבל קובץ
    קטן — הדף ייפול חזרה לקובץ המלא ויעבוד, רק לאט יותר.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gen, kept = doc["generated"], set()
    for slug, ch in doc["channels"].items():
        name = _SAFE.sub("", slug)
        if not name:
            continue
        kept.add(name + ".json")
        body = json.dumps({"generated": gen, "source": ch["source"],
                           "programs": ch["programs"]}, ensure_ascii=False)
        tmp = OUT_DIR / (name + ".json.tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(OUT_DIR / (name + ".json"))
    # ערוץ שהוסר מהמיפוי לא ישאיר אחריו לוח מת שימשיך להיות מוגש
    for old in OUT_DIR.glob("*.json"):
        if old.name not in kept:
            old.unlink(missing_ok=True)
    return len(kept)


def main():
    doc, (hits, empty, fell, filled) = build()
    doc = merge_previous(doc)
    if "--stdout" in sys.argv:
        print(json.dumps({k: len(v["programs"]) for k, v in doc["channels"].items()},
                         ensure_ascii=False, indent=1))
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        tmp.replace(OUT)                            # כתיבה אטומית
        write_per_channel(doc)
    total = sum(len(v["programs"]) for v in doc["channels"].values())
    print(f"נכתב {OUT.name}: {len(doc['channels'])} ערוצים (וואלה {hits['w']}, "
          f"isramedia {hits['i']}, yes {hits['y']}, HOT {hits['h']}, "
          f"FreeTV {hits['f']}, ריקים {empty})"
          + (f" · {fell} נפלו למקור גיבוי" if fell else "")
          + (f" · {filled} הושלמו מחור" if filled else "")
          + f" · {total} תוכניות")

if __name__ == "__main__":
    main()
