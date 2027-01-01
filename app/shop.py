"""Loads the shop profile: everything that is specific to one client."""
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List
from zoneinfo import ZoneInfo

from app.config import ROOT, settings
from app.holidays import REGIONS, public_holidays

DAY_NAMES = {
    "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}


def day_and_date(d: date, lang: str) -> str:
    """'Montag, 04.01.', 'Monday, 4 January'."""
    day = DAY_NAMES[lang][d.weekday()]
    return f"{day}, {d.day:02d}.{d.month:02d}." if lang == "de" else f"{day}, {d.day} {d.strftime('%B')}"


@dataclass
class Hours:
    timezone: str = "Europe/Berlin"
    open: int = 9
    close: int = 17
    days: List[int] = field(default_factory=lambda: [0, 1, 2, 3, 4])
    holidays: str = ""   # "DE" (nationwide), "DE-BE" (Berlin) or "" to ignore public holidays

    def __post_init__(self) -> None:
        if self.holidays and self.holidays not in REGIONS:
            raise ValueError(f"Unknown holidays region {self.holidays!r} in shop.json. Use one of: {', '.join(REGIONS)}")

    def is_holiday(self, day: date) -> bool:
        return date(day.year, day.month, day.day) in public_holidays(self.holidays, day.year)

    def _opens_on(self, day: date) -> bool:
        return day.weekday() in self.days and not self.is_holiday(day)

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    def is_open(self, now: datetime | None = None) -> bool:
        now = now or self.now()
        return self._opens_on(now) and self.open <= now.hour < self.close

    def next_open(self, lang: str = "en", now: datetime | None = None) -> str:
        """'heute um 9 Uhr', 'on Monday at 9:00'. Skips weekends (v1 promised Saturdays) and public holidays."""
        now = now or self.now()
        for offset in range(60):   # enough for a shop that opens one day a week
            day = now + timedelta(days=offset)
            if not self._opens_on(day) or (offset == 0 and now.hour >= self.open):
                continue
            # From 7 days on, a weekday alone would sound like this week
            name = day_and_date(day, lang) if offset >= 7 else DAY_NAMES[lang][day.weekday()]
            if lang == "de":
                when = {0: "heute", 1: "morgen"}.get(offset, f"am {name}")
                return f"{when} um {self.open} Uhr"
            when = {0: "today", 1: "tomorrow"}.get(offset, f"on {name}")
            return f"{when} at {self.open}:00"
        return "bald" if lang == "de" else "soon"


@dataclass
class Shop:
    id: str
    name: str
    sells: Dict[str, str]
    support_email: str
    greeting: Dict[str, str]
    suggestions: Dict[str, List[str]]
    hours: Hours
    currency: str = "EUR"
    default_language: str = "de"
    accent: str = "#7A1F4B"
    order_prefix: str = "BG"
    order_digits: int = 5
    fictional: bool = False
    folder: Path = Path(".")

    def text(self, mapping: Dict[str, str], lang: str) -> str:
        return mapping.get(lang) or mapping.get(self.default_language) or next(iter(mapping.values()))

    @property
    def order_example(self) -> str:
        return f"{self.order_prefix}-{'12345678'[: self.order_digits]}"

    def load_json(self, name: str) -> list:
        path = self.folder / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


@lru_cache(maxsize=1)
def get_shop() -> Shop:
    folder = ROOT / "shops" / settings.SHOP_ID
    data = json.loads((folder / "shop.json").read_text(encoding="utf-8"))
    data["hours"] = Hours(**data.get("hours", {}))
    return Shop(folder=folder, **data)
