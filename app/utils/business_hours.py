from datetime import datetime
import pytz
from app.config import settings


class BusinessHours:
    def __init__(self):
        try:
            self.tz = pytz.timezone(settings.BUSINESS_TIMEZONE)
        except Exception:
            self.tz = pytz.UTC
        self.start = settings.BUSINESS_HOURS_START
        self.end = settings.BUSINESS_HOURS_END

    def is_open(self) -> bool:
        now = datetime.now(self.tz)
        # Monday=0 … Friday=4; skip weekends
        if now.weekday() >= 5:
            return False
        return self.start <= now.hour < self.end

    def next_open_time(self) -> str:
        now = datetime.now(self.tz)
        if now.weekday() >= 5:
            days_ahead = 7 - now.weekday()
            return f"Monday at {self.start:02d}:00"
        if now.hour < self.start:
            return f"today at {self.start:02d}:00"
        return f"tomorrow at {self.start:02d}:00"


business_hours = BusinessHours()
