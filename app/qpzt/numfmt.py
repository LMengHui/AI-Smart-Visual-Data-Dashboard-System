import math
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

EPSILON = 1e-9


def to_float(value, default=0.0):
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return default
        return float(value)
    text = str(value).strip()
    if not text:
        return default
    text = text.replace(",", "").replace("，", "")
    percent = text.endswith("%")
    if percent:
        text = text[:-1]
    try:
        number = float(text)
    except ValueError:
        cleaned = "".join(ch for ch in text if ch.isdigit() or ch in ".-+")
        try:
            number = float(cleaned)
        except ValueError:
            return default
    if percent:
        number = number / 100.0
    return number


def round_half_up(value, decimals=2):
    try:
        target = Decimal(str(float(value)))
    except (InvalidOperation, ValueError, TypeError):
        return 0.0
    quant = Decimal("1").scaleb(-int(decimals))
    return float(target.quantize(quant, rounding=ROUND_HALF_UP))


def thousands(value, decimals=0):
    text = "{:,.%df}" % int(decimals)
    return text.format(round_half_up(value, decimals))


def compact(value):
    number = to_float(value)
    sign = "-" if number < 0 else ""
    absolute = abs(number)
    if absolute >= 100000000:
        return "%s%s亿" % (sign, round_half_up(absolute / 100000000.0, 2))
    if absolute >= 10000:
        return "%s%s万" % (sign, round_half_up(absolute / 10000.0, 2))
    return "%s%s" % (sign, round_half_up(absolute, 2))


def percent(part, whole, decimals=2):
    whole = to_float(whole)
    if abs(whole) < EPSILON:
        return None
    return round_half_up(to_float(part) / whole * 100.0, decimals)


def change_rate(current, previous, decimals=2):
    previous = to_float(previous)
    if abs(previous) < EPSILON:
        return None
    return round_half_up((to_float(current) - previous) / abs(previous) * 100.0, decimals)


def safe_div(a, b, default=0.0):
    b = to_float(b)
    if abs(b) < EPSILON:
        return default
    return to_float(a) / b


def clamp(value, low, high):
    return max(low, min(high, value))


def human_bytes(size):
    units = ["B", "KB", "MB", "GB"]
    value = float(size or 0)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return "%.1f %s" % (value, unit)
        value /= 1024.0
    return "%.1f GB" % value


def duration_ms(start, end):
    return int(max(0, (end - start).total_seconds() * 1000))
