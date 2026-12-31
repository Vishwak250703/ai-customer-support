"""German public holidays, calculated so nobody has to update a list every year."""
from datetime import date, timedelta
from functools import lru_cache

# "DE" is every nationwide holiday. Other states can be added here.
REGIONS = ("DE", "DE-BE")


def easter_sunday(year: int) -> date:
    """Gregorian computus (Meeus/Jones/Butcher)."""
    a, (b, c) = year % 19, divmod(year, 100)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=32)
def public_holidays(region: str, year: int) -> frozenset:
    if not region:
        return frozenset()
    easter = easter_sunday(year)
    days = {date(year, month, day) for month, day in ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26))}
    # Good Friday, Easter Monday, Ascension Day, Whit Monday
    days |= {easter + timedelta(days=offset) for offset in (-2, 1, 39, 50)}
    if region == "DE-BE":
        days.add(date(year, 3, 8))   # International Women's Day, a holiday in Berlin
    return frozenset(days)
