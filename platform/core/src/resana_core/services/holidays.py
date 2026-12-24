from dataclasses import dataclass
from datetime import date, timedelta

from hijridate import Gregorian, Hijri

from ahanroba_common.jalali import from_jalali

SOLAR = (
    (1, 1, "nowruz", "نوروز", "Nowruz"),
    (1, 2, "nowruz", "نوروز", "Nowruz"),
    (1, 3, "nowruz", "نوروز", "Nowruz"),
    (1, 4, "nowruz", "نوروز", "Nowruz"),
    (1, 12, "republic_day", "روز جمهوری اسلامی", "Islamic Republic Day"),
    (1, 13, "nature_day", "روز طبیعت", "Nature Day"),
    (3, 14, "khomeini_demise", "رحلت امام خمینی", "Demise of Imam Khomeini"),
    (3, 15, "khordad_uprising", "قیام ۱۵ خرداد", "15 Khordad Uprising"),
    (11, 22, "revolution_day", "پیروزی انقلاب اسلامی", "Revolution Day"),
    (12, 29, "oil_nationalization", "ملی شدن صنعت نفت", "Oil Nationalization Day"),
)
LUNAR = (
    (1, 9, "tasua", "تاسوعا", "Tasua"),
    (1, 10, "ashura", "عاشورا", "Ashura"),
    (2, 20, "arbaeen", "اربعین", "Arbaeen"),
    (2, 28, "prophet_demise", "رحلت پیامبر و شهادت امام حسن", "Demise of the Prophet"),
    (3, 8, "askari_martyrdom", "شهادت امام حسن عسکری", "Martyrdom of Imam Hasan Askari"),
    (3, 17, "prophet_birth", "میلاد پیامبر و امام صادق", "Birth of the Prophet"),
    (6, 3, "fatima_martyrdom", "شهادت حضرت فاطمه", "Martyrdom of Fatima"),
    (7, 13, "ali_birth", "ولادت امام علی", "Birth of Imam Ali"),
    (7, 27, "mabath", "مبعث", "Mab'ath"),
    (8, 15, "mahdi_birth", "ولادت امام مهدی", "Birth of Imam Mahdi"),
    (9, 21, "ali_martyrdom", "شهادت امام علی", "Martyrdom of Imam Ali"),
    (10, 1, "eid_fitr", "عید فطر", "Eid al-Fitr"),
    (10, 2, "eid_fitr", "عید فطر", "Eid al-Fitr"),
    (10, 25, "sadiq_martyrdom", "شهادت امام صادق", "Martyrdom of Imam Sadiq"),
    (12, 10, "eid_adha", "عید قربان", "Eid al-Adha"),
    (12, 18, "eid_ghadir", "عید غدیر", "Eid al-Ghadir"),
)


@dataclass(frozen=True, slots=True)
class Holiday:
    day: date
    key: str
    title_fa: str
    title_en: str
    calendar: str


def _hijri_to_date(year: int, month: int, day: int) -> date | None:
    try:
        g = Hijri(year, month, day).to_gregorian()
    except ValueError, OverflowError:
        return None
    return date(g.year, g.month, g.day)


def official_holidays(jalali_year: int) -> list[Holiday]:
    start = from_jalali(jalali_year, 1, 1)
    end = from_jalali(jalali_year + 1, 1, 1)
    out = [
        Holiday(from_jalali(jalali_year, m, d), key, fa, en, "solar") for m, d, key, fa, en in SOLAR
    ]
    first = Gregorian(start.year, start.month, start.day).to_hijri().year
    for hy in (first - 1, first, first + 1):
        for m, d, key, fa, en in LUNAR:
            day = _hijri_to_date(hy, m, d)
            if day and start <= day < end:
                out.append(Holiday(day, key, fa, en, "lunar"))
        rabi = _hijri_to_date(hy, 3, 1)
        if rabi:
            last_safar = rabi - timedelta(days=1)
            if start <= last_safar < end:
                out.append(
                    Holiday(
                        last_safar,
                        "reza_martyrdom",
                        "شهادت امام رضا",
                        "Martyrdom of Imam Reza",
                        "lunar",
                    )
                )
    unique: dict[tuple[date, str], Holiday] = {(h.day, h.key): h for h in out}
    return sorted(unique.values(), key=lambda h: (h.day, h.key))
