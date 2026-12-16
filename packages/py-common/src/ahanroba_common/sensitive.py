import re
from enum import StrEnum

from ahanroba_common.normalize import fold, tokens


class SensitiveAttribute(StrEnum):
    AGE = "age"
    BIRTH_DATE = "birth_date"
    GENDER = "gender"
    MARITAL_STATUS = "marital_status"
    RELIGION = "religion"
    ETHNICITY = "ethnicity"
    MILITARY_SERVICE = "military_service"
    PHOTO = "photo"
    BIRTHPLACE = "birthplace"


_COLUMN_PATTERNS: dict[SensitiveAttribute, tuple[str, ...]] = {
    SensitiveAttribute.AGE: ("سن", "age", "ساله"),
    SensitiveAttribute.BIRTH_DATE: ("تاریختولد", "تولد", "birth", "dob", "dateofbirth", "متولد"),
    SensitiveAttribute.GENDER: ("جنسیت", "جنس", "gender", "sex"),
    SensitiveAttribute.MARITAL_STATUS: ("تاهل", "تأهل", "متاهل", "marital", "married"),
    SensitiveAttribute.RELIGION: ("مذهب", "دین", "religion", "faith"),
    SensitiveAttribute.ETHNICITY: ("قومیت", "نژاد", "ethnic", "race"),
    SensitiveAttribute.MILITARY_SERVICE: (
        "نظاموظیفه",
        "سربازی",
        "خدمتسربازی",
        "معافیت",
        "military",
        "conscription",
    ),
    SensitiveAttribute.PHOTO: ("عکس", "تصویر", "photo", "picture", "avatar", "image"),
    SensitiveAttribute.BIRTHPLACE: ("محلتولد", "شهرتولد", "birthplace", "placeofbirth"),
}
_QUERY_TOKENS: dict[SensitiveAttribute, frozenset[str]] = {
    SensitiveAttribute.AGE: frozenset({"سن", "age", "aged", "ساله", "جوان", "young", "old", "سنی"}),
    SensitiveAttribute.BIRTH_DATE: frozenset({"متولد", "تولد", "born", "birth", "dob"}),
    SensitiveAttribute.GENDER: frozenset(
        {
            "زن",
            "مرد",
            "خانم",
            "آقا",
            "بانو",
            "زنان",
            "مردان",
            "خانم\u200cها",
            "آقایان",
            "دختر",
            "پسر",
            "female",
            "male",
            "woman",
            "women",
            "man",
            "men",
            "gender",
            "جنسیت",
            "lady",
            "ladies",
            "girl",
            "boy",
            "khanom",
            "agha",
        }
    ),
    SensitiveAttribute.MARITAL_STATUS: frozenset(
        {"متاهل", "متأهل", "مجرد", "تاهل", "married", "single", "marital"}
    ),
    SensitiveAttribute.RELIGION: frozenset(
        {
            "مذهب",
            "دین",
            "مسلمان",
            "شیعه",
            "مسیحی",
            "یهودی",
            "زرتشتی",
            "بهایی",
            "religion",
            "religious",
            "muslim",
            "christian",
            "jewish",
            "shia",
            "sunni",
        }
    ),
    SensitiveAttribute.ETHNICITY: frozenset({"قومیت", "نژاد", "ethnicity", "ethnic", "race"}),
    SensitiveAttribute.MILITARY_SERVICE: frozenset(
        {"سربازی", "معافیت", "military", "conscription"}
    ),
    SensitiveAttribute.PHOTO: frozenset(
        {"عکس", "photo", "picture", "خوش\u200cچهره", "خوشچهره", "ظاهر"}
    ),
    SensitiveAttribute.BIRTHPLACE: frozenset({"birthplace", "زادگاه"}),
}
# A digit run is only matched from its first digit and never given back, so a long run
# of digits costs one pass instead of one pass per digit.
_RUN = "(?<!\\d)\\d++"
_PHRASES: dict[SensitiveAttribute, tuple[re.Pattern[str], ...]] = {
    SensitiveAttribute.AGE: (
        re.compile(f"{_RUN}\\s*ساله"),
        re.compile("(زیر|بالای|کمتر از|بیشتر از)\\s*\\d+\\s*سال(?!\\s*(سابقه|تجربه))"),
        re.compile(
            "\\b(under|over|below|above)\\s+\\d+\\b(?!\\+?\\s*(years?|yrs?)?\\s*(of\\s+)?(experience|exp))"
        ),
        re.compile(f"{_RUN}\\s*(years?|yrs?)\\s*old"),
        re.compile("دهه\\s*(ی\\s*)?\\d+"),
    ),
    SensitiveAttribute.MILITARY_SERVICE: (
        re.compile("نظام\\s*وظیفه"),
        re.compile("پایان\\s*خدمت"),
        re.compile("military\\s+service"),
    ),
    SensitiveAttribute.BIRTHPLACE: (
        re.compile("(شهر|محل)\\s*تولد"),
        re.compile("place\\s+of\\s+birth"),
    ),
    SensitiveAttribute.BIRTH_DATE: (re.compile("تاریخ\\s*تولد"), re.compile("date\\s+of\\s+birth")),
}


def detect_sensitive_column(header: str) -> SensitiveAttribute | None:
    key = re.sub("[\\s_\\-.]+", "", fold(header))
    for attr, needles in _COLUMN_PATTERNS.items():
        if any(n in key for n in needles):
            return attr
    return None


_COUNT = (
    f"({_RUN}|یک|دو|سه|چهار|پنج|شش|شیش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده"
    "|شانزده|هفده|هجده|نوزده|بیست|سی|چند|نیم)"
)
_SPAN = f"{_COUNT}(\\s*و\\s*{_COUNT})?\\s*ساله"
_DURATION_OF = "(سابقه|تجربه|قرارداد|دوره|همکاری|پروژه|فعالیت)"
# Only a suffix such as "‌ی" or "‌تان" sits between the span and the word it measures.
_EXPERIENCE = re.compile(
    f"{_DURATION_OF}\u200c?ی?\\s*(کاری?\\s*)?{_SPAN}\\S*|{_SPAN}\\S{{0,12}}\\s*{_DURATION_OF}"
)


def detect_sensitive_terms(text: str) -> list[SensitiveAttribute]:
    found: list[SensitiveAttribute] = []
    cleaned = _EXPERIENCE.sub(" ", text)
    toks = set(tokens(cleaned))
    folded = _EXPERIENCE.sub(" ", fold(text))
    lowered = cleaned.casefold()
    for attr, words in _QUERY_TOKENS.items():
        if toks & {fold(w) for w in words}:
            found.append(attr)
    for attr, patterns in _PHRASES.items():
        if attr not in found and any(p.search(folded) or p.search(lowered) for p in patterns):
            found.append(attr)
    return found


SENSITIVE_FILTER_KEYS = frozenset(
    {
        "age",
        "min_age",
        "max_age",
        "gender",
        "sex",
        "marital_status",
        "religion",
        "ethnicity",
        "military_service",
        "photo",
        "has_photo",
        "birth_date",
        "birth_year",
        "birthplace",
        "nationality_ethnicity",
    }
)


def sensitive_filter_keys(filters: dict[str, object]) -> list[str]:
    return sorted(k for k in filters if k.casefold() in SENSITIVE_FILTER_KEYS)
