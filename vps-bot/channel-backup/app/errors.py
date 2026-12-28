class Flood(Exception):
    def __init__(self, seconds):
        super().__init__("המתנה %d שניות" % seconds)
        self.seconds = seconds


class LoggedOut(Exception):
    """החשבון נותק או נחסם."""


class NoAccess(Exception):
    """החשבון לא יכול לקרוא מהמקור או לפרסם בגיבוי."""


class Net(Exception):
    """תקלה זמנית. ייתכן שהפעולה האחרונה כן בוצעה."""


class NoSpace(Exception):
    """אין מקום פנוי בדיסק."""


class Rejected(Exception):
    """טלגרם דחתה את הבקשה, היא בוודאות לא בוצעה."""


class Paused(Exception):
    """הופעלה הפסקה זמנית באמצע העלאה."""


class Removed(Exception):
    """החשבון הוסר בזמן הפסקה זמנית."""
