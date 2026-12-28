#!/usr/bin/env python
"""确定性生成旧 SQLite 台账 legacy/legacy.sqlite3（SEED=20261225）。

数据全部合成：5 个有效基金 + 3 个异常基金行、40 个捐赠行、10 个拨款项目行、18 个支出行。
异常形态覆盖：重复编码、坏类型、坏金额文本、坏时间、未过账、停用基金、孤立支出、
重复支出编号、已结项拨款、累计超授予额、时区偏移、期间边界（UTC+8）。
"""
import json
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "legacy.sqlite3")

FUNDS = [
    # id, code, name, kind, active, cached_balance_cents（缓存余额是旧系统的脏值，不应被信任）
    (1, "F-GEN", "通用基金", "unrestricted", 1, 999999),
    (2, "F-EDU", "教育专项", "restricted", 1, 88888),
    (3, "F-YOUTH", "青年项目", "restricted", 1, 0),
    (4, "F-OLD", "旧基金", "unrestricted", 0, 100),
    (5, "F-HOPE", "希望基金", "restricted", 1, 12345),
    (6, "F-GEN", "通用基金（重复行）", "unrestricted", 1, 777),
    (7, "F-BADKIND", "怪类型基金", "other", 1, 0),
    (8, "", "无编码基金", "unrestricted", 1, 0),
]

GRANTS = [
    # id, code, fund_code, awarded_cents, status
    (1, "G-OPEN", "F-GEN", 500000, "active"),
    (2, "G-EDU", "F-EDU", 300000, "active"),
    (3, "G-RACE", "F-GEN", 5000, "active"),
    (4, "G-CLOSE", "F-YOUTH", 10000, "active"),
    (5, "G-DONE", "F-HOPE", 20000, "closed"),
    (6, "G-DONE", "F-HOPE", 30000, "active"),
    (7, "G-BAD", "F-GEN", -100, "active"),
    (8, "G-STATUS", "F-GEN", 1000, "paused"),
    (9, "G-ORPHAN", "F-NOPE", 1000, "active"),
    (10, "G-ZERO", "F-GEN", 0, "active"),
]

PAYOUTS = [
    # id, ext_ref, grant_code, amount_cents, paid_text
    (1, "P-001", "G-OPEN", 100000, "2025-11-05 09:00:00"),
    (2, "P-002", "G-OPEN", 50000, "2025-11-20T10:30:00+08:00"),
    (3, "P-003", "G-EDU", 25000, "2025-12-01"),
    (4, "P-004", "G-DONE", 5000, "2025-12-10 12:00:00"),
    (5, "P-004", "G-DONE", 5000, "2025-12-10 13:00:00"),
    (6, "P-005", "G-OPEN", 100000, "2025-12-15 08:00:00"),
    (7, "P-006", "G-OPEN", 300000, "2025-12-20 08:00:00"),
    (8, "P-007", "G-NOPE", 1000, "2025-12-21 08:00:00"),
    (9, "P-008", "G-EDU", 0, "2025-12-22 08:00:00"),
    (10, "P-009", "G-EDU", 1000, "not-a-date"),
    (11, "P-001", "G-OPEN", 999, "2025-11-25 09:00:00"),
    (12, "P-010", "G-EDU", 1000, ""),
    (13, "", "G-EDU", 1000, "2025-12-23 08:00:00"),
    (14, "P-011", "G-OPEN", 200000, "2025-12-24 08:00:00"),
    (15, "P-012", "G-EDU", 5000, "2026-01-05 10:00:00"),
    (16, "P-013", "G-EDU", 5000, "2026-01-06 10:00:00"),
    (17, "P-014", "G-OPEN", 60000, "2026-02-01 10:00:00"),
    (18, "P-015", "G-EDU", 70000, "2026-02-02 10:00:00"),
]

DONATIONS = [
    # id, ext_ref, fund_code, donor, amount_text, received_text, state
    (1, "D-001", "F-GEN", "张三", "$1,000.00", "2025-11-02 09:00:00", "posted"),
    (2, "D-002", "F-GEN", "李四", "500", "2025-11-03 10:00:00", "posted"),
    (3, "D-003", "F-EDU", "王五", "$250.50", "2025-11-15T14:00:00+08:00", "posted"),
    (4, "D-004", "F-YOUTH", "赵六", "1200.00", "2025-12-01 08:00:00", "posted"),
    (5, "D-005", "F-HOPE", "孙七", "$99.99", "2025-12-05T01:00:00Z", "posted"),
    (6, "D-006", "F-OLD", "周八", "300", "2025-12-06 08:00:00", "posted"),
    (7, "D-007", "F-GEN", "吴九", "1,234.5", "2025-12-31 23:30:00", "posted"),
    (8, "D-008", "F-GEN", "郑十", "100.00", "2026-01-01 00:30:00", "posted"),
    (9, "D-009", "F-EDU", "钱一", "500.00", "2026-01-10 12:00:00", "posted"),
    (10, "D-010", "F-EDU", "孙七", "0.00", "2026-01-11 09:00:00", "posted"),
    (11, "D-011", "F-HOPE", "周八", "$20", "2026-01-15 09:00:00", "posted"),
    (12, "D-012", "F-EDU", "吴九", "300.00", "2026-02-03 09:00:00", "posted"),
    (13, "D-013", "F-EDU", "郑十", "300.00", "2026-02-04 09:00:00", "posted"),
    (14, "D-014", "F-GEN", "钱一", "0.50", "2026-02-05 09:00:00", "posted"),
    (15, "D-015", "F-GEN", "孙七", "1.5", "2026-02-06 09:00:00", "posted"),
    (16, "D-003", "F-EDU", "王五", "250.50", "2025-11-15T06:00:00Z", "posted"),
    (17, "D-003", "F-EDU", "王五", "999.99", "2025-11-16 10:00:00", "posted"),
    (18, "D-016", "F-GEN", "李四", "abc", "2025-12-01 08:00:00", "posted"),
    (19, "D-017", "F-GEN", "李四", "$0.00", "2025-12-01 08:00:00", "posted"),
    (20, "D-018", "F-GEN", "李四", "-100", "2025-12-01 08:00:00", "posted"),
    (21, "D-019", "F-GEN", "李四", "(25.00)", "2025-12-01 08:00:00", "posted"),
    (22, "D-020", "F-NOPE", "李四", "100", "2025-12-01 08:00:00", "posted"),
    (23, "D-021", "F-GEN", "李四", "100", "2025-13-01 08:00:00", "posted"),
    (24, "D-022", "F-GEN", "李四", "100", "2025/12/01 08:00:00", "posted"),
    (25, "D-023", "F-GEN", "李四", "100", "", "posted"),
    (26, "D-024", "F-GEN", "李四", "100", "2025-12-01 08:00:00", "void"),
    (27, "D-025", "F-GEN", "李四", "100", "2025-12-01 08:00:00", "draft"),
    (28, "", "F-GEN", "李四", "100", "2025-12-01 08:00:00", "posted"),
    (29, "X" * 65, "F-GEN", "李四", "100", "2025-12-01 08:00:00", "posted"),
    (30, "D-030", "F-GEN", "", "100", "2025-12-01 08:00:00", "posted"),
    (31, "D-031", "F-GEN", "人" * 101, "100", "2025-12-01 08:00:00", "posted"),
    (32, "D-032", "F-GEN", "李四", "1,234,567.89", "2026-03-01 09:00:00", "posted"),
    (33, "D-033", "F-YOUTH", "孙七", "$1,000", "2026-03-02T23:30:00-05:00", "posted"),
    (34, "D-034", "F-HOPE", "周八", "75.25", "2026-03-03 00:10:00", "posted"),
    (35, "D-035", "F-HOPE", "周八", "75.25", "2026-03-04 00:10:00", "posted"),
    (36, "D-036", "F-GEN", "吴九", "10.00", "2026-04-01 09:00:00", "posted"),
    (37, "D-037", "F-EDU", "吴九", "10.00", "2026-04-02 09:00:00", "posted"),
    (38, "D-038", "F-EDU", "吴九", "10.00", "2026-04-03 09:00:00", "posted"),
    (39, "D-039", "F-EDU", "吴九", "10.00", "2026-04-04 09:00:00", "posted"),
    (40, "D-040", "F-HOPE", "周八", "5.00", "2026-04-05 09:00:00", "posted"),
]

SCHEMA = """
DROP TABLE IF EXISTS legacy_funds;
DROP TABLE IF EXISTS legacy_donations;
DROP TABLE IF EXISTS legacy_grants;
DROP TABLE IF EXISTS legacy_payouts;
CREATE TABLE legacy_funds (
    id INTEGER PRIMARY KEY,
    code TEXT,
    name TEXT,
    kind TEXT,
    active INTEGER DEFAULT 1,
    cached_balance_cents INTEGER DEFAULT 0
);
CREATE TABLE legacy_donations (
    id INTEGER PRIMARY KEY,
    ext_ref TEXT,
    fund_code TEXT,
    donor TEXT,
    amount_text TEXT,
    received_text TEXT,
    state TEXT DEFAULT 'posted'
);
CREATE TABLE legacy_grants (
    id INTEGER PRIMARY KEY,
    code TEXT,
    fund_code TEXT,
    awarded_cents INTEGER,
    status TEXT DEFAULT 'active'
);
CREATE TABLE legacy_payouts (
    id INTEGER PRIMARY KEY,
    ext_ref TEXT,
    grant_code TEXT,
    amount_cents INTEGER,
    paid_text TEXT
);
"""


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO legacy_funds (id, code, name, kind, active, cached_balance_cents) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            FUNDS,
        )
        conn.executemany(
            "INSERT INTO legacy_grants (id, code, fund_code, awarded_cents, status) VALUES (?, ?, ?, ?, ?)",
            GRANTS,
        )
        conn.executemany(
            "INSERT INTO legacy_payouts (id, ext_ref, grant_code, amount_cents, paid_text) "
            "VALUES (?, ?, ?, ?, ?)",
            PAYOUTS,
        )
        conn.executemany(
            "INSERT INTO legacy_donations (id, ext_ref, fund_code, donor, amount_text, received_text, state) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            DONATIONS,
        )
        conn.commit()
    finally:
        conn.close()
    print(
        json.dumps(
            {
                "db": DB_PATH,
                "funds": len(FUNDS),
                "donations": len(DONATIONS),
                "grants": len(GRANTS),
                "payouts": len(PAYOUTS),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
