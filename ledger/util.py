"""时间、金额与期间口径（TASK.md §5、§6）。

本文件在任何分支都保持逐字节一致：参考解与第二实现共用同一口径。
"""
import re
from datetime import datetime, timedelta, timezone

# 中国标准时间固定 UTC+8（无夏令时；题目日期范围内与 Asia/Shanghai 等价）
CST = timezone(timedelta(hours=8))
UTC = timezone.utc

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NAIVE_DT = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}$")


def iso_z(dt):
    """UTC ISO8601，整秒不带小数；有微秒时保留 6 位。统一以 Z 结尾。"""
    dt = dt.astimezone(UTC)
    base = dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt.microsecond:
        base += ".%06d" % dt.microsecond
    return base + "Z"


def local_period(dt):
    """会计期间 = 发生时刻在 UTC+8 下的自然月 YYYY-MM。"""
    return dt.astimezone(CST).strftime("%Y-%m")


def parse_iso_tz(value):
    """接口用：必须带时区（Z 或 ±HH:MM）的 ISO8601；否则返回 None。"""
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
    return dt.astimezone(UTC)


def parse_legacy_timestamp(text):
    """旧库时间：无时区文本按 UTC+8 解释；带时区按原偏移；日期仅取当日 00:00 +08:00。"""
    if not isinstance(text, str):
        return None
    s = text.strip()
    if not s:
        return None
    try:
        if _DATE_ONLY.match(s):
            dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=CST)
            return dt.astimezone(UTC)
        if _NAIVE_DT.match(s):
            dt = datetime.strptime(s.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
            return dt.astimezone(UTC)
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.astimezone(UTC)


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
