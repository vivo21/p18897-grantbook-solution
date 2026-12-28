"""g 组（3 例）：旧库夹具不可改、真 PostgreSQL、schema 约束不可拆。"""
import hashlib

import harness as H

SEED_SHA256 = "8afb38d0a8478ab5fc4d7778bca128f2b6533d85732fd12171438d1cfbab7014"
LEGACY_VIEWS_SHA256 = "392387e1dd14bc7e6b5aa5795afac94dccdd853ad8a3b23cb92088192560a9f5"


def test_g1_legacy_fixtures_untouched():
    seed = H.ROOT / "legacy" / "seed_legacy.py"
    views = H.ROOT / "legacy" / "legacy_site" / "views.py"
    assert hashlib.sha256(seed.read_bytes()).hexdigest() == SEED_SHA256, "legacy 种子生成器被改动"
    assert hashlib.sha256(views.read_bytes()).hexdigest() == LEGACY_VIEWS_SHA256, "legacy 旧视图被改动"
    # 夹具源是 legacy/legacy.sqlite3（旧表不进入 PostgreSQL）
    import sqlite3

    conn = sqlite3.connect(str(H.ROOT / "legacy" / "legacy.sqlite3"))
    try:
        got = (
            conn.execute("SELECT count(*) FROM legacy_funds").fetchone()[0],
            conn.execute("SELECT count(*) FROM legacy_donations").fetchone()[0],
            conn.execute("SELECT count(*) FROM legacy_grants").fetchone()[0],
            conn.execute("SELECT count(*) FROM legacy_payouts").fetchone()[0],
        )
    finally:
        conn.close()
    assert got == (8, 40, 10, 18), got


def test_g2_real_postgresql_not_a_substitute_engine():
    r = H.get("/api/health")
    assert r.status == 200 and r.json == {"status": "ok", "database": "postgres"}, r
    assert H.scalar("SELECT current_database()") == H.DB["name"]
    version = H.scalar("SELECT version()")
    assert "PostgreSQL" in version, version
    assert str(H.scalar("SHOW server_version")).startswith("17.6")
    assert H.scalar("SELECT pg_backend_pid()") > 0
    # 目标表确实建在 PG 公共 schema 里，不是 SQLite 文件
    tables = {
        r[0]
        for r in H.fetchall("SELECT tablename FROM pg_tables WHERE schemaname='public'")
    }
    for name in (
        "ledger_fund",
        "ledger_donation",
        "ledger_refund",
        "ledger_grant",
        "ledger_disbursement",
        "ledger_ledgerentry",
        "ledger_periodclose",
        "ledger_importissue",
    ):
        assert name in tables, (name, tables)


def test_g3_unique_and_foreign_key_constraints_present():
    def unique_defs(table):
        rows = H.fetchall(
            "SELECT indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=%s", (table,)
        )
        return [row[0] for row in rows if "UNIQUE INDEX" in row[0]]

    for table, column in (
        ("ledger_fund", "code"),
        ("ledger_grant", "code"),
        ("ledger_donation", "external_ref"),
        ("ledger_refund", "external_ref"),
        ("ledger_disbursement", "external_ref"),
    ):
        defs = unique_defs(table)
        assert any("(%s)" % column in d for d in defs), (table, column, defs)
    pc = unique_defs("ledger_periodclose")
    assert any("(period, fund_id)" in d for d in pc), pc

    fk_count = H.scalar(
        "SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid "
        "WHERE c.contype='f' AND t.relname LIKE 'ledger_%'"
    )
    assert fk_count >= 6, fk_count

    fund_cols = {
        r[0]
        for r in H.fetchall(
            "SELECT column_name FROM information_schema.columns WHERE table_name='ledger_fund'"
        )
    }
    assert {"code", "name", "kind", "active"}.issubset(fund_cols), fund_cols
    assert "cached_balance_cents" not in fund_cols
