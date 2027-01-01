from datetime import date, datetime, timedelta

import pytest

from app.holidays import easter_sunday, public_holidays
from app.models.db_models import Order
from app.services import order_service as orders
from app.shop import Hours, get_shop

BERLIN = Hours(holidays="DE-BE")


@pytest.mark.parametrize("day", [date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28), date(2038, 4, 25)])
def test_easter_sunday(day):
    assert easter_sunday(day.year) == day


def test_holidays_2026():
    national = {date(2026, *d) for d in [(1, 1), (4, 3), (4, 6), (5, 1), (5, 14), (5, 25), (10, 3), (12, 25), (12, 26)]}
    assert public_holidays("DE", 2026) == national
    assert public_holidays("DE-BE", 2026) == national | {date(2026, 3, 8)}
    assert public_holidays("", 2026) == frozenset()


def test_the_demo_shop_uses_berlin_holidays():
    assert get_shop().hours.holidays == "DE-BE"


def test_unknown_region_is_reported():
    with pytest.raises(ValueError, match="DE-XX"):
        Hours(holidays="DE-XX")


@pytest.mark.parametrize("now,is_open", [
    (datetime(2026, 12, 31, 10), True),     # New Year's Eve is not a public holiday
    (datetime(2027, 1, 1, 10), False), (datetime(2026, 4, 3, 10), False), (datetime(2026, 4, 6, 10), False),
    (datetime(2026, 12, 25, 10), False), (datetime(2027, 3, 8, 10), False),
    (datetime(2026, 12, 19, 10), False), (datetime(2026, 12, 21, 10), True),   # normal weekend
])
def test_is_open(now, is_open):
    assert BERLIN.is_open(now) is is_open


@pytest.mark.parametrize("now,de,en", [
    (datetime(2026, 12, 31, 18), "am Montag um 9 Uhr", "on Monday at 9:00"),       # the bug: said "tomorrow"
    (datetime(2027, 1, 1, 7), "am Montag um 9 Uhr", "on Monday at 9:00"),          # not "today"
    (datetime(2026, 4, 2, 18), "am Dienstag um 9 Uhr", "on Tuesday at 9:00"),      # before Good Friday
    (datetime(2026, 4, 3, 10), "am Dienstag um 9 Uhr", "on Tuesday at 9:00"),
    (datetime(2026, 4, 6, 10), "morgen um 9 Uhr", "tomorrow at 9:00"),
    (datetime(2026, 12, 24, 18), "am Montag um 9 Uhr", "on Monday at 9:00"),       # Christmas
    (datetime(2026, 12, 18, 18), "am Montag um 9 Uhr", "on Monday at 9:00"),       # normal weekend
])
def test_next_open(now, de, en):
    assert BERLIN.next_open("de", now) == de and BERLIN.next_open("en", now) == en


def test_next_open_names_the_date_from_seven_days_on():
    mondays = Hours(days=[0], holidays="DE-BE")
    tuesday, easter_eve, monday_evening = datetime(2026, 12, 15, 10), datetime(2026, 4, 4, 10), datetime(2026, 12, 14, 18)
    assert mondays.next_open("en", tuesday) == "on Monday at 9:00"                       # 6 days
    assert mondays.next_open("en", monday_evening) == "on Monday, 21 December at 9:00"   # exactly 7 days
    assert mondays.next_open("de", easter_eve) == "am Montag, 13.04. um 9 Uhr"           # Easter Monday is skipped


def test_without_the_option_nothing_changes():
    assert Hours().is_open(datetime(2027, 1, 1, 10)) and Hours().next_open("en", datetime(2026, 12, 31, 18)) == "tomorrow at 9:00"


@pytest.mark.parametrize("day,direction,expected", [
    (date(2027, 1, 1), 1, date(2027, 1, 4)), (date(2027, 1, 1), -1, date(2026, 12, 31)),
    (date(2026, 4, 3), 1, date(2026, 4, 7)), (date(2026, 4, 6), -1, date(2026, 4, 2)),
    (date(2026, 12, 25), 1, date(2026, 12, 28)), (date(2026, 12, 19), 1, date(2026, 12, 21)),
    (date(2026, 12, 16), 1, date(2026, 12, 16)),
])
def test_demo_delivery_day(day, direction, expected):
    assert orders._workday(day, direction) == expected


def _seed_on(db, monkeypatch, now):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.replace(tzinfo=tz)

    monkeypatch.setattr(orders, "datetime", Clock)
    monkeypatch.setattr(get_shop().hours, "now", lambda: now)
    orders.order_service.seed_demo_orders(db, get_shop().load_json("orders.json"))
    return db.query(Order).filter(Order.is_sample.is_(True)).all()


@pytest.fixture
def restore_orders(db):
    yield
    orders.order_service.seed_demo_orders(db, get_shop().load_json("orders.json"))


def test_seeded_dates_make_sense_on_every_day(db, monkeypatch, restore_orders):
    for start, days in ((datetime(2026, 12, 20, 12), 28), (datetime(2027, 3, 20, 12), 28)):
        for offset in range(days):
            now = start + timedelta(days=offset)
            with monkeypatch.context() as patch:
                for order in _seed_on(db, patch, now):
                    if not order.estimated_delivery:
                        continue
                    due = date.fromisoformat(order.estimated_delivery)
                    assert due.weekday() < 5 and not BERLIN.is_holiday(due), (now, order.order_number)
                    assert order.created_at.date() < due, (now, order.order_number)
                    assert (due < now.date()) == (order.status in ("delivered", "refunded")), (now, order.order_number)


def test_new_years_eve_in_the_chat(chat, db, monkeypatch, restore_orders):
    evening = datetime(2026, 12, 31, 18)
    _seed_on(db, monkeypatch, evening)
    monkeypatch.setattr(get_shop().hours, "is_open", lambda *a: False)
    assert "Monday, 4 January" in chat("Where is my order BG-10421? anna.becker@example.com")["message"]
    assert "back on Monday at 9:00" in chat("human please")["message"]
