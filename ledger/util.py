"""时间、金额与期间口径（TASK.md §3、§5、§6）。

本文件在任何分支都保持逐字节一致：参考解与第二实现共用同一口径。
"""
import re
from datetime import datetime, time, timedelta, timezone

# 中国标准时间固定 UTC+8（无夏令时；题目日期范围内与 Asia/Shanghai 等价）
CST = timezone(timedelta(hours=8))
UTC = timezone.utc

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NAIVE_DT = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}$")


def iso_z(dt):
    """UTC ISO8601，整秒不带小数；有微秒时保留 6 位。统一以 Z 结尾。

    年份固定四位零填充（如 0001-01-01T00:00:00Z）。不用 strftime("%Y")：
    Linux/glibc 的 %Y 对年 < 1000 不补零，会把 0001 年写成 1-01-01。
    """
    dt = dt.astimezone(UTC)
    base = "%04d-%02d-%02dT%02d:%02d:%02d" % (
        dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second,
    )
    if dt.microsecond:
        base += ".%06d" % dt.microsecond
    return base + "Z"


def local_period(dt):
    """会计期间 = 发生时刻在 UTC+8 下的自然月 YYYY-MM（年份固定四位）。"""
    local = dt.astimezone(CST)
    return "%04d-%02d" % (local.year, local.month)


def local_date_str(dt):
    """UTC+8 本地日期 YYYY-MM-DD（年份固定四位；CSV「发生日期」用）。"""
    local = dt.astimezone(CST)
    return "%04d-%02d-%02d" % (local.year, local.month, local.day)


def local_day_end_utc(day):
    """本地日 day 的次日 00:00（UTC+8）对应的 UTC 时刻（= 当日 16:00Z；固定 +8，无夏令时）。

    返回 CSV 日期闭区间的「不含上界」。9999-12-31 也在此可表示（9999-12-31T16:00:00Z）。
    """
    return datetime.combine(day, time(16, 0), tzinfo=UTC)


def local_day_start_utc(day):
    """本地日 day 00:00（UTC+8）对应的 UTC 时刻。

    本地日 0001-01-01 的下界早于 Python datetime 可表示范围（年 0），此时返回 None，
    表示不设下界：任何可存储的 occurred_at 都不早于该本地日。
    """
    try:
        return local_day_end_utc(day) - timedelta(days=1)
    except OverflowError:
        return None


def parse_iso_tz(value):
    """接口用：必须带时区（Z 或 ±HH:MM）的 ISO8601 时间；且换算成 UTC 以及 UTC+8 会计期间后
    都必须落在 Python datetime 可表示范围内（年 1..9999）。任一条件不满足返回 None，
    由调用方统一报 422（`<字段> 必须是包含时区的 ISO8601 时间`），不让极端偏移触发 500。

    例：`0001-01-01T00:00:00+08:00` 的 UTC 落在年 0；`9999-12-31T23:59:59Z` 的 UTC+8 落在年 10000。
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    try:
        utc_dt = dt.astimezone(UTC)
        utc_dt.astimezone(CST)  # 会计期间（UTC+8）也必须可表示
    except (OverflowError, ValueError):
        return None
    return utc_dt


def parse_legacy_timestamp(text):
    """旧库时间：无时区文本按 UTC+8 解释；带时区按原偏移；日期仅取当日 00:00 +08:00。

    换算为 UTC 与 UTC+8 会计期间都必须可表示；越界（年 0 / 10000）视为无法解析（bad_timestamp）。
    """
    if not isinstance(text, str):
        return None
    s = text.strip()
    if not s:
        return None
    try:
        if _DATE_ONLY.match(s):
            dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=CST)
            utc_dt = dt.astimezone(UTC)
        elif _NAIVE_DT.match(s):
            dt = datetime.strptime(s.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
            utc_dt = dt.astimezone(UTC)
        else:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None or dt.utcoffset() is None:
                return None
            utc_dt = dt.astimezone(UTC)
        utc_dt.astimezone(CST)
    except (ValueError, OverflowError):
        return None
    return utc_dt


_MONEY = re.compile(r"^\d+(\.\d{1,2})?$")


def parse_legacy_money(text):
    """旧库金额文本 → 整数分；无法解析返回 None。

    允许：首尾空白、$、千分位逗号、1–2 位小数、括号负数与前置负号。
    """
    if not isinstance(text, str):
        return None
    s = text.strip().replace(",", "").replace("$", "").strip()
    if not s:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    elif s.startswith("-"):
        negative = True
        s = s[1:].strip()
    if not _MONEY.match(s):
        return None
    whole, _, frac = s.partition(".")
    frac = (frac + "00")[:2]
    cents = int(whole) * 100 + int(frac)
    return -cents if negative else cents
