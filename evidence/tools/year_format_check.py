"""跨平台四位年份输出自检：直接调用 ledger.util，不依赖数据库或 Django 设置。

用法： python evidence/tools/year_format_check.py
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ledger.util import iso_z, local_date_str, local_period  # noqa: E402

UTC = timezone.utc
CASES = [
    (datetime(1, 1, 1, 0, 0, 0, tzinfo=UTC), "0001-01-01T00:00:00Z", "0001-01", "0001-01-01"),
    (datetime(1, 1, 1, 7, 59, 59, tzinfo=UTC), "0001-01-01T07:59:59Z", "0001-01", "0001-01-01"),
    (datetime(12, 31, 31, 23, 59, 59, tzinfo=UTC), "0031-12-31T23:59:59Z", "0032-01", "0032-01-01"),
    (datetime(999, 12, 31, 23, 59, 59, tzinfo=UTC), "0999-12-31T23:59:59Z", "1000-01", "1000-01-01"),
    (datetime(1000, 1, 1, 0, 0, 0, tzinfo=UTC), "1000-01-01T00:00:00Z", "1000-01", "1000-01-01"),
    (datetime(9999, 12, 31, 15, 59, 59, tzinfo=UTC), "9999-12-31T15:59:59Z", "9999-12", "9999-12-31"),
    (datetime(2026, 12, 31, 16, 30, 0, tzinfo=UTC), "2026-12-31T16:30:00Z", "2027-01", "2027-01-01"),
]
print("platform:", sys.platform, "python:", sys.version.split()[0])
for dt, want_iso, want_period, want_date in CASES:
    got = (iso_z(dt), local_period(dt), local_date_str(dt))
    want = (want_iso, want_period, want_date)
    print(dt.isoformat(), "->", got)
    assert got == want, (dt, got, want)
print("year_format_check: %d/%d OK" % (len(CASES), len(CASES)))
