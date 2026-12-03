from .. import timex

PERIODS = ("day", "week", "month")


def _at(moment, run_time):
    hour, minute = [int(part) for part in timex.parse_time(run_time).split(":")]
    return moment.replace(hour=hour, minute=minute, second=0, microsecond=0)


def next_run(task, base=None):
    base = base or timex.now()
    period = task.get("period") or "day"
    if period not in PERIODS:
        period = "day"
    run_time = task.get("run_time") or "09:00"
    if period == "day":
        candidate = _at(base, run_time)
        if candidate <= base:
            candidate = _at(timex.add_days(base, 1), run_time)
        return candidate
    if period == "week":
        weekday = int(task.get("weekday") or 1)
        weekday = max(1, min(7, weekday))
        offset = (weekday - base.isoweekday()) % 7
        candidate = _at(timex.add_days(base, offset), run_time)
        if candidate <= base:
            candidate = _at(timex.add_days(candidate, 7), run_time)
        return candidate
    monthday = int(task.get("monthday") or 1)
    monthday = max(1, min(28, monthday))
    year = base.year
    month = base.month
    day = min(monthday, timex.month_days(year, month))
    candidate = _at(base.replace(year=year, month=month, day=day), run_time)
    if candidate <= base:
        nxt = timex.add_months(base.replace(day=1), 1)
        day = min(monthday, timex.month_days(nxt.year, nxt.month))
        candidate = _at(nxt.replace(day=day), run_time)
    return candidate


def normalize(payload):
    period = payload.get("period") or "day"
    if period not in PERIODS:
        period = "day"
    run_time = timex.parse_time(payload.get("run_time") or "09:00")
    weekday = int(payload.get("weekday") or 1)
    weekday = max(1, min(7, weekday))
    monthday = int(payload.get("monthday") or 1)
    monthday = max(1, min(28, monthday))
    return {
        "period": period,
        "run_time": run_time,
        "weekday": weekday,
        "monthday": monthday,
    }


def describe(task):
    period = task.get("period") or "day"
    run_time = task.get("run_time") or "09:00"
    if period == "day":
        return "每天 %s" % run_time
    if period == "week":
        return "每%s %s" % (timex.WEEKDAYS[int(task.get("weekday") or 1) - 1], run_time)
    return "每月 %d 日 %s" % (int(task.get("monthday") or 1), run_time)


def upcoming(tasks, limit=8):
    pairs = []
    for item in tasks:
        if not item.get("next_run_at"):
            continue
        pairs.append((item["next_run_at"], item))
    pairs.sort(key=lambda pair: pair[0])
    return [pair[1] for pair in pairs[:limit]]
