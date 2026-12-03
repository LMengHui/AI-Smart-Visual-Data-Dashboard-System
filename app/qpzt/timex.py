import re
from datetime import date, datetime, timedelta

HOUR_MINUTE = re.compile(r"^\d{1,2}:\d{2}$")

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def now():
    return datetime.now()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return date.today()


def stamp(moment=None):
    return (moment or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")


def parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    normalized = text.replace("/", "-").replace(".", "-")
    formats = ("%Y-%m-%d", "%Y%m%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m")
    for candidate in (normalized, text):
        for fmt in formats:
            try:
                parsed = datetime.strptime(candidate, fmt)
            except ValueError:
                continue
            if fmt == "%Y-%m":
                return parsed.date().replace(day=1)
            return parsed.date()
    return None


def parse_time(value, fallback="09:00"):
    text = str(value or "").strip()
    if not HOUR_MINUTE.match(text):
        return fallback
    hour, minute = text.split(":")
    hour = int(hour)
    minute = int(minute)
    if hour > 23 or minute > 59:
        return fallback
    return "%02d:%02d" % (hour, minute)


def add_days(value, days):
    return value + timedelta(days=days)


def add_months(value, months):
    year = value.year + (value.month - 1 + months) // 12
    month = (value.month - 1 + months) % 12 + 1
    day = min(value.day, month_days(year, month))
    return date(year, month, day)


def month_days(year, month):
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - timedelta(days=1)).day


def period_key(value, period):
    if period == "month":
        return value.strftime("%Y-%m")
    if period == "week":
        year, week, _ = value.isocalendar()
        return "%04d-W%02d" % (year, week)
    return value.strftime("%Y-%m-%d")


def period_bounds(key, period):
    if period == "month":
        start = datetime.strptime(key, "%Y-%m").date()
        return start, date(start.year, start.month, month_days(start.year, start.month))
    if period == "week":
        year, week = key.split("-W")
        start = date.fromisocalendar(int(year), int(week), 1)
        return start, add_days(start, 6)
    start = parse_date(key)
    return start, start


def shift_key(key, period, step):
    start, _ = period_bounds(key, period)
    if period == "month":
        return period_key(add_months(start, step), period)
    if period == "week":
        return period_key(add_days(start, 7 * step), period)
    return period_key(add_days(start, step), period)


def key_range(start_key, end_key, period):
    current = start_key
    guard = 0
    result = []
    while guard < 800:
        result.append(current)
        nxt = shift_key(current, period, 1)
        if nxt > end_key:
            break
        current = nxt
        guard += 1
    return result


def default_range(days=30):
    end = today()
    return (add_days(end, -days + 1)).strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def relative_label(period, step):
    if step == 0:
        return "本期"
    if step == -1:
        return "上期"
    if step == -7:
        return "上周同期"
    if step == -365:
        return "去年同期"
    return shift_label(period, step)


def shift_label(period, step):
    unit = {"day": "天", "week": "周", "month": "月"}.get(period, "期")
    if step > 0:
        return "后%d%s" % (step, unit)
    return "前%d%s" % (-step, unit)


def elapsed_text(milliseconds):
    if milliseconds is None:
        return "-"
    if milliseconds < 1000:
        return "%d 毫秒" % int(milliseconds)
    if milliseconds < 60000:
        return "%.1f 秒" % (milliseconds / 1000.0)
    return "%.1f 分" % (milliseconds / 60000.0)
