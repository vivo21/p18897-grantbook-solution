"""m 组（6 例）：legacy SQLite → PostgreSQL 迁移的导入、清洗、去重、隔离与守恒。

本文件在「刚完成迁移的干净库」上断言绝对数（run.sh 把它排在最前）。
期望值来自独立 oracle（evidence/tools/oracle_expected.py），以字面量写死。
"""
from datetime import datetime, timezone

import harness as H

EXPECTED_LEGACY = {"funds": 8, "donations": 40, "grants": 10, "payouts": 18}
EXPECTED_REASONS = {
    "bad_amount": 1,
    "bad_donation_ref": 2,
    "bad_donor": 2,
    "bad_fund_field": 1,
    "bad_fund_kind": 1,
    "bad_grant_awarded": 2,
    "bad_grant_status": 1,
    "bad_payout_ref": 1,
    "bad_timestamp": 5,
    "donation_not_posted": 2,
    "duplicate_donation_ref": 2,
    "duplicate_fund_code": 1,
    "duplicate_grant_code": 1,
    "duplicate_payout_ref": 2,
    "grant_closed": 1,
    "inactive_fund": 1,
    "non_positive_amount": 5,
    "orphan_payout": 1,
    "over_awarded": 2,
    "unknown_fund": 2,
}
UTC = timezone.utc


def test_m1_funds_imported_and_deduped():
    rows = H.fetchall("SELECT code, name, kind, active FROM ledger_fund ORDER BY code")
    assert rows == [
        ("F-EDU", "教育专项", "restricted", True),
        ("F-GEN", "通用基金", "unrestricted", True),
        ("F-HOPE", "希望基金", "restricted", True),
        ("F-OLD", "旧基金", "unrestricted", False),
        ("F-YOUTH", "青年项目", "restricted", True),
    ], rows
    # 重复编码 F-GEN 保留 id 最小的一行（id=1），缓存列不落入新库
    assert H.scalar("SELECT count(*) FROM ledger_fund WHERE code='F-GEN'") == 1
    assert H.scalar("SELECT name FROM ledger_fund WHERE code='F-GEN'") == "通用基金"
    assert H.scalar(
        "SELECT count(*) FROM ledger_importissue WHERE source_table='legacy_funds' AND reason='duplicate_fund_code' AND source_row_id=6"
    ) == 1

    r = H.get("/api/funds")
    assert r.status == 200, r
    body = r.json
    assert set(body) == {"items", "total"} and body["total"] == 5
    assert [i["code"] for i in body["items"]] == ["F-EDU", "F-GEN", "F-HOPE", "F-OLD", "F-YOUTH"]
    for item in body["items"]:
        assert set(item) == H.FUND_KEYS, item
        assert item["balance_cents"] == H.BALANCES[item["code"]]
    by_code = {i["code"]: i for i in body["items"]}
    assert by_code["F-GEN"] == {
        "code": "F-GEN",
        "name": "通用基金",
        "kind": "unrestricted",
        "active": True,
        "balance_cents": 123291439,
        "donation_cents": 123741439,
        "refund_cents": 0,
        "disbursement_cents": 450000,
        "donation_count": 8,
    }
    assert by_code["F-EDU"]["donation_cents"] == 138050
    assert by_code["F-EDU"]["disbursement_cents"] == 105000
    assert by_code["F-HOPE"]["balance_cents"] == 27549 and by_code["F-HOPE"]["donation_count"] == 5
    assert by_code["F-OLD"] == {
        "code": "F-OLD",
        "name": "旧基金",
        "kind": "unrestricted",
        "active": False,
        "balance_cents": 0,
        "donation_cents": 0,
        "refund_cents": 0,
        "disbursement_cents": 0,
        "donation_count": 0,
    }


def test_m2_donations_amount_timezone_and_period():
    assert H.scalar("SELECT count(*) FROM ledger_donation") == 22
    # 金额文本：$ / 千分位 / 1–2 位小数 全部转成整数分
    got = H.fetchone(
        "SELECT amount_cents, received_at FROM ledger_donation WHERE external_ref='D-003'"
    )
    assert got == (25050, datetime(2025, 11, 15, 6, 0, tzinfo=UTC)), got
    # 无时区文本按 +08:00 解释：2025-12-31 23:30 → 15:30Z，期间仍是 2025-12
    got = H.fetchone(
        "SELECT d.amount_cents, d.received_at, e.period, e.amount_cents FROM ledger_donation d "
        "JOIN ledger_ledgerentry e ON e.ref=d.external_ref AND e.kind='donation' "
        "WHERE d.external_ref='D-007'"
    )
    assert got == (123450, datetime(2025, 12, 31, 15, 30, tzinfo=UTC), "2025-12", 123450), got
    # UTC+8 跨年边界：2026-01-01 00:30 +08 → 2025-12-31 16:30Z，期间按本地月 = 2026-01
    got = H.fetchone(
        "SELECT d.received_at, e.period FROM ledger_donation d "
        "JOIN ledger_ledgerentry e ON e.ref=d.external_ref AND e.kind='donation' "
        "WHERE d.external_ref='D-008'"
    )
    assert got == (datetime(2025, 12, 31, 16, 30, tzinfo=UTC), "2026-01"), got
    # 带偏移时间按瞬时等价：2026-03-02T23:30:00-05:00 = 2026-03-03T04:30:00Z
    got = H.fetchone("SELECT amount_cents, received_at FROM ledger_donation WHERE external_ref='D-033'")
    assert got == (100000, datetime(2026, 3, 3, 4, 30, tzinfo=UTC)), got
    # Z 时间原样：2025-12-05T01:00:00Z
    got = H.fetchone("SELECT amount_cents, received_at FROM ledger_donation WHERE external_ref='D-005'")
    assert got == (9999, datetime(2025, 12, 5, 1, 0, tzinfo=UTC)), got
    # 大额与小数：1,234,567.89 → 123456789；1.5 → 150；0.50 → 50
    assert H.scalar("SELECT amount_cents FROM ledger_donation WHERE external_ref='D-032'") == 123456789
    assert H.scalar("SELECT amount_cents FROM ledger_donation WHERE external_ref='D-015'") == 150
    assert H.scalar("SELECT amount_cents FROM ledger_donation WHERE external_ref='D-014'") == 50


def test_m3_duplicates_voids_and_quarantine():
    assert H.scalar("SELECT count(*) FROM ledger_importissue") == 36
    rows = H.fetchall("SELECT reason, count(*) FROM ledger_importissue GROUP BY reason ORDER BY reason")
    assert dict(rows) == EXPECTED_REASONS, dict(rows)
    # 重复 D-003：保留发生时间最早的一条（id=3 的 2025-11-15T06:00:00Z），另一条入隔离
    assert H.scalar("SELECT amount_cents FROM ledger_donation WHERE external_ref='D-003'") == 25050
    dups = H.fetchall(
        "SELECT source_row_id FROM ledger_importissue WHERE source_table='legacy_donations' "
        "AND reason='duplicate_donation_ref' ORDER BY source_row_id"
    )
    assert dups == [(16,), (17,)], dups
    # void / draft 不入账
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref IN ('D-024','D-025')") == 0
    assert H.scalar(
        "SELECT count(*) FROM ledger_importissue WHERE reason='donation_not_posted' AND source_row_id IN (26,27)"
    ) == 2
    # 停用基金、未知基金、坏金额、坏时间、坏捐赠人、坏编号都不入账
    for ref in ("D-006", "D-020", "D-010", "D-016", "D-017", "D-018", "D-019", "D-021", "D-022", "D-023", "D-030", "D-031"):
        assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref=%s", (ref,)) == 0, ref
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE length(external_ref) > 64") == 0
    # 停用基金 F-OLD 余额为 0，不因脏缓存列变成 100
    assert H.db_balance("F-OLD") == 0


def test_m4_grants_and_payouts_rules():
    rows = H.fetchall("SELECT code, awarded_cents, status FROM ledger_grant ORDER BY code")
    assert rows == [
        ("G-CLOSE", 10000, "active"),
        ("G-DONE", 20000, "closed"),
        ("G-EDU", 300000, "active"),
        ("G-OPEN", 500000, "active"),
        ("G-RACE", 5000, "active"),
    ], rows
    assert H.scalar("SELECT count(*) FROM ledger_disbursement") == 8
    totals = dict(
        H.fetchall(
            "SELECT g.code, COALESCE(SUM(d.amount_cents), 0) FROM ledger_grant g "
            "LEFT JOIN ledger_disbursement d ON d.grant_id=g.id GROUP BY g.code ORDER BY g.code"
        )
    )
    assert totals == {"G-CLOSE": 0, "G-DONE": 0, "G-EDU": 105000, "G-OPEN": 450000, "G-RACE": 0}, totals
    refs = {r[0] for r in H.fetchall("SELECT external_ref FROM ledger_disbursement")}
    assert refs == {"P-001", "P-002", "P-003", "P-005", "P-011", "P-012", "P-013", "P-015"}, refs
    # 累计超授予额、已结项拨款、孤立拨款、坏时间/坏金额/坏编号都不入账
    issues = dict(
        H.fetchall(
            "SELECT reason, count(*) FROM ledger_importissue WHERE source_table='legacy_payouts' GROUP BY reason"
        )
    )
    assert issues == {
        "bad_payout_ref": 1,
        "bad_timestamp": 2,
        "duplicate_payout_ref": 2,
        "grant_closed": 1,
        "non_positive_amount": 1,
        "orphan_payout": 1,
        "over_awarded": 2,
    }, issues
    # 余额（台账口径）= 已导入捐赠 − 已导入支出
    for code in ("F-EDU", "F-GEN", "F-HOPE", "F-OLD", "F-YOUTH"):
        assert H.db_balance(code) == H.BALANCES[code], code
    # 台账 = 22 条捐赠 + 8 条支出
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry") == 30
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE kind='donation'") == 22
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE kind='disbursement'") == 8
    assert H.scalar("SELECT SUM(amount_cents) FROM ledger_ledgerentry") == 123572038


def test_m5_report_literals_and_conservation():
    first = H.STATE["first_migration"]
    assert first["returncode"] == 0, first
    report = first["report"]
    assert report is not None, first
    assert report["legacy_counts"] == EXPECTED_LEGACY, report["legacy_counts"]
    assert report["imported"] == H.IMPORTED, report["imported"]
    assert report["quarantined"] == H.QUARANTINED, report["quarantined"]
    assert report["reasons"] == EXPECTED_REASONS, report["reasons"]
    assert report["balances"] == H.BALANCES, report["balances"]
    # 守恒：每基金余额 == 台账合计 == 捐赠合计 − 支出合计
    for code, expected in H.BALANCES.items():
        ledger = H.db_balance(code)
        donations = H.scalar(
            "SELECT COALESCE(SUM(d.amount_cents), 0) FROM ledger_donation d JOIN ledger_fund f ON f.id=d.fund_id WHERE f.code=%s",
            (code,),
        )
        disbursements = H.scalar(
            "SELECT COALESCE(SUM(x.amount_cents), 0) FROM ledger_disbursement x "
            "JOIN ledger_grant g ON g.id=x.grant_id JOIN ledger_fund f ON f.id=g.fund_id WHERE f.code=%s",
            (code,),
        )
        assert ledger == expected and ledger == donations - disbursements, (code, ledger, expected)
    # 每笔台账都有业务来源，无孤儿行
    assert H.scalar(
        "SELECT count(*) FROM ledger_ledgerentry e WHERE e.kind='donation' AND NOT EXISTS "
        "(SELECT 1 FROM ledger_donation d WHERE d.external_ref=e.ref)"
    ) == 0
    assert H.scalar(
        "SELECT count(*) FROM ledger_ledgerentry e WHERE e.kind='disbursement' AND NOT EXISTS "
        "(SELECT 1 FROM ledger_disbursement x WHERE x.external_ref=e.ref)"
    ) == 0


def test_m6_rerun_is_idempotent():
    second = H.run_migrate_legacy()
    assert second["returncode"] == 0, second
    assert second["report"] == H.STATE["first_migration"]["report"]
    counts = H.fetchone(
        "SELECT (SELECT count(*) FROM ledger_fund), (SELECT count(*) FROM ledger_grant), "
        "(SELECT count(*) FROM ledger_donation), (SELECT count(*) FROM ledger_disbursement), "
        "(SELECT count(*) FROM ledger_ledgerentry), (SELECT count(*) FROM ledger_importissue), "
        "(SELECT count(*) FROM ledger_refund), (SELECT count(*) FROM ledger_periodclose)"
    )
    assert counts == (5, 5, 22, 8, 30, 36, 0, 0), counts
    r = H.get("/api/funds")
    assert r.status == 200
    assert {i["code"]: i["balance_cents"] for i in r.json["items"]} == H.BALANCES
    # 重建式导入后仍无旧系统的脏缓存值（999999 等）
    assert all(i["balance_cents"] != 999999 for i in r.json["items"])
