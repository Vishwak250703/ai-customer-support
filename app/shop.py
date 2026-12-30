"""Loads the shop profile: everything that is specific to one client."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List
from zoneinfo import ZoneInfo

from app.config import ROOT, settings

DAY_NAMES = {
    "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}


@dataclass
class Hours:
    timezone: str = "Europe/Berlin"
    open: int = 9
    close: int = 17
    days: List[int] = field(default_factory=lambda: [0, 1, 2, 3, 4])

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    def is_open(self, now: datetime | None = None) -> bool:
        now = now or self.now()
        return now.weekday() in self.days and self.open <= now.hour < self.close

    def next_open(self, lang: str = "en", now: datetime | None = None) -> str:
        """'heute um 9 Uhr', 'on Monday at 9:00'. Skips weekends (v1 promised Saturdays)."""
        now = now or self.now()
        for offset in range(8):
            day = now + timedelta(days=offset)
            if day.weekday() not in self.days or (offset == 0 and now.hour >= self.open):
                continue
            if lang == "de":
                when = {0: "heute", 1: "morgen"}.get(offset, f"am {DAY_NAMES['de'][day.weekday()]}")
                return f"{when} um {self.open} Uhr"
            when = {0: "today", 1: "tomorrow"}.get(offset, f"on {DAY_NAMES['en'][day.weekday()]}")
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
