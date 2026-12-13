"""Mission-clock helpers. A mission has a start clock (HH:MM:SS); every record stores
seconds since mission start (t_sec), and the wall-clock time is derived from it.
That lets a 15-second clip behave like 'midnight at the gate'."""
import re


def to_sec(c):
    p = [int(x) for x in str(c).strip().split(":")]
    while len(p) < 3:
        p.append(0)
    return p[0] * 3600 + p[1] * 60 + p[2]


def fmt(sec):
    sec = int(round(sec)) % 86400
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def rel(start, clock):
    """Seconds from mission start to a wall-clock time (wraps past midnight)."""
    return float((to_sec(clock) - to_sec(start)) % 86400)


def clock_at(start, t_sec):
    return fmt(to_sec(start) + float(t_sec or 0))


def is_clock(s):
    return bool(re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", str(s).strip()))


def is_night(sec_of_day, start=22, end=6):
    h = (sec_of_day % 86400) / 3600
    return (h >= start or h < end) if start > end else (start <= h < end)
