import re
import unicodedata

ZWNJ = "\u200c"
_CHAR_MAP = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "أ": "ا",
        "إ": "ا",
        "ٱ": "ا",
        "\u200d": "",
        "\u200e": "",
        "\u200f": "",
        "ـ": "",
        "\xa0": " ",
        **{chr(1776 + i): str(i) for i in range(10)},
        **{chr(1632 + i): str(i) for i in range(10)},
    }
)
_DIACRITICS = re.compile("[ً-ٰٟۖ-ۭ]")
_SPACES = re.compile("[ \\t\\r\\f\\v]+")
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_TOKEN_SPLIT = re.compile("[\\s\u200c,،;؛:/|()\\[\\]{}«»\\\"'!?؟.]+")


def normalize_fa(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_CHAR_MAP)
    text = _DIACRITICS.sub("", text)
    text = re.sub(f"{ZWNJ}+", ZWNJ, text)
    text = re.sub(f" ?{ZWNJ} ?", ZWNJ, text)
    return _SPACES.sub(" ", text).strip()


def fold(text: str) -> str:
    return normalize_fa(text).replace(ZWNJ, "").casefold()


def tokens(text: str) -> list[str]:
    folded = normalize_fa(text).casefold()
    return [t for t in _TOKEN_SPLIT.split(folded) if t]


def to_fa_digits(value: str | int) -> str:
    return str(value).translate(_FA_DIGITS)


def to_latin_digits(value: str) -> str:
    return value.translate(_CHAR_MAP)


_NON_DIGITS = re.compile("\\D")
_EMAIL_RE = re.compile("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")


def normalize_phone(raw: str, default_country: str = "98") -> str | None:
    text = to_latin_digits(raw.strip())
    plus = text.startswith("+")
    digits = _NON_DIGITS.sub("", text)
    if not digits:
        return None
    if plus:
        e164 = digits
    elif digits.startswith("00"):
        e164 = digits[2:]
    elif digits.startswith("0") and len(digits) == 11 and (default_country == "98"):
        e164 = default_country + digits[1:]
    elif len(digits) == 10 and digits.startswith("9") and (default_country == "98"):
        e164 = default_country + digits
    elif digits.startswith(default_country) and len(digits) >= 11:
        e164 = digits
    else:
        return None
    if not 8 <= len(e164) <= 15:
        return None
    if e164.startswith("98") and (not re.fullmatch("98(9\\d{9}|[1-8]\\d{9})", e164)):
        return None
    return f"+{e164}"


def normalize_email(raw: str) -> str | None:
    email = to_latin_digits(raw.strip()).casefold()
    if not _EMAIL_RE.match(email):
        return None
    local, _, domain = email.partition("@")
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}•••@{domain}" if domain else "•••"


def mask_phone(phone: str) -> str:
    return f"{phone[:4]}•••{phone[-2:]}" if len(phone) > 6 else "•••"


_FA_CONSONANTS = {
    "ب": "b",
    "پ": "p",
    "ت": "t",
    "ث": "s",
    "ج": "j",
    "چ": "C",
    "ح": "h",
    "خ": "x",
    "د": "d",
    "ذ": "z",
    "ر": "r",
    "ز": "z",
    "ژ": "j",
    "س": "s",
    "ش": "S",
    "ص": "s",
    "ض": "z",
    "ط": "t",
    "ظ": "z",
    "غ": "q",
    "ف": "f",
    "ق": "q",
    "ک": "k",
    "گ": "g",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "ه": "h",
}
_FA_VOWELS = set("اآءئؤعیو")
_LATIN_DIGRAPHS = [
    ("kh", "x"),
    ("gh", "q"),
    ("sh", "S"),
    ("ch", "C"),
    ("zh", "j"),
    ("ph", "f"),
    ("th", "s"),
    ("ck", "k"),
]
_LATIN_SINGLE = {"c": "k", "w": "v", "y": "", "q": "q", "x": "x"}
_LATIN_VOWELS = set("aeiou")


def _skeleton_fa(word: str) -> str:
    out: list[str] = []
    for i, ch in enumerate(word):
        if ch == "و":
            out.append("v" if i == 0 else "")
        elif ch == "ی":
            out.append("y" if i == 0 else "")
        elif ch in _FA_VOWELS or (ch == "ه" and i == len(word) - 1 and (i > 0)):
            continue
        else:
            out.append(_FA_CONSONANTS.get(ch, ""))
    return "".join(out)


def _skeleton_latin(word: str) -> str:
    w = word.casefold()
    for src, dst in _LATIN_DIGRAPHS:
        w = w.replace(src, dst)
    if w.endswith("h") and len(w) > 1 and (w[-2] in _LATIN_VOWELS):
        w = w[:-1]
    out: list[str] = []
    for i, ch in enumerate(w):
        if ch in _LATIN_VOWELS:
            continue
        if ch == "y":
            out.append("y" if i == 0 else "")
        elif ch in _LATIN_SINGLE:
            out.append(_LATIN_SINGLE[ch])
        elif ch.isalpha():
            out.append(ch)
    return "".join(out)


def _collapse(s: str) -> str:
    return re.sub("(.)\\1+", "\\1", s)


def name_key(name: str) -> str:
    parts: list[str] = []
    for tok in tokens(name):
        is_fa = any("\u0600" <= ch <= "ۿ" for ch in tok)
        sk = _collapse(_skeleton_fa(tok) if is_fa else _skeleton_latin(tok))
        if sk:
            parts.append(sk.casefold())
    return " ".join(sorted(parts))
