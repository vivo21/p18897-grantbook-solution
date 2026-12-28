"""legacy SQLite → PostgreSQL 数据迁移（initial workspace / main：半成品，缺陷 D7）。

现状：只把旧基金和旧捐赠「能读多少读多少」塞进新表——
- 不去重、不隔离、不写 ImportIssue；空引用、坏金额、坏时间直接跳过；
- 未过账（void/draft）与停用基金的捐赠也照样导入；
- 拨款项目与支出整块没做；
- 报告里的 imported/quarantined/balances 与实际口径不一致。

目标规则（TASK.md §6）要求重建式导入 + 去重 + 隔离 + 拨款/支出 + 精确报告。
"""
import json
import sqlite3

from django.db import transaction

from .models import (
    Disbursement,
    Donation,
    Fund,
    Grant,
    ImportIssue,
    LedgerEntry,
    PeriodClose,
    Refund,
)
from .util import local_period, parse_legacy_timestamp

FUND_KINDS = {"restricted", "unrestricted"}


def _naive_cents(text):
    try:
        raw = str(text or "").replace("$", "").replace(",", "").strip()
        if raw.startswith("(") and raw.endswith(")"):
            raw = "-" + raw[1:-1]
        return int(round(float(raw) * 100))
    except (TypeError, ValueError):
        return None


def run(legacy_path):
    conn = sqlite3.connect(legacy_path)
    try:
        fund_rows = conn.execute("SELECT id, code, name, kind, active FROM legacy_funds ORDER BY id").fetchall()
        grant_rows = conn.execute("SELECT id, code, fund_code, awarded_cents, status FROM legacy_grants ORDER BY id").fetchall()
        donation_rows = conn.execute(
            "SELECT id, ext_ref, fund_code, donor, amount_text, received_text, state FROM legacy_donations ORDER BY id"
        ).fetchall()
        payout_rows = conn.execute(
            "SELECT id, ext_ref, grant_code, amount_cents, paid_text FROM legacy_payouts ORDER BY id"
        ).fetchall()
    finally:
        conn.close()

    with transaction.atomic():
        for model in (PeriodClose, LedgerEntry, Refund, Disbursement, Donation, Grant, Fund, ImportIssue):
            model.objects.all().delete()

        fund_map = {}
        for row_id, code, name, kind, active in fund_rows:
            code = (code or "").strip()
            name = (name or "").strip()
            kind = (kind or "").strip()
            if not code or len(code) > 32 or not name or kind not in FUND_KINDS:
                continue  # D7：坏基金行直接丢，不记录隔离原因
            if code in fund_map:
                continue
            fund = Fund.objects.create(code=code, name=name[:100], kind=kind, active=bool(active))
            fund_map[code] = fund

        donation_count = 0
        balances = {code: 0 for code in fund_map}
        for row_id, ext_ref, fund_code, donor, amount_text, received_text, state in donation_rows:
            fund = fund_map.get((fund_code or "").strip())
            if fund is None:
                continue
            cents = _naive_cents(amount_text)
            received_at = parse_legacy_timestamp(received_text)
            if cents is None or cents <= 0 or received_at is None:
                continue
            ref = (ext_ref or "").strip() or "legacy-%d" % row_id
            if len(ref) > 64:
                continue
            if Donation.objects.filter(external_ref=ref).exists():
                continue  # D7：按旧表 id 顺序保留第一条，而不是按发生时间最早
            # D7：不检查 state 是否为 posted、不检查基金是否停用
            Donation.objects.create(
                external_ref=ref,
                fund=fund,
                donor_name=(donor or "").strip()[:100] or "匿名",
                amount_cents=cents,
                received_at=received_at,
            )
            LedgerEntry.objects.create(
                fund=fund,
                kind="donation",
                amount_cents=cents,
                ref=ref,
                occurred_at=received_at,
                period=local_period(received_at),
            )
            donation_count += 1
            balances[fund.code] += cents

    return {
        "legacy_counts": {
            "funds": len(fund_rows),
            "donations": len(donation_rows),
            "grants": len(grant_rows),
            "payouts": len(payout_rows),
        },
        "imported": {"funds": len(fund_map), "grants": 0, "donations": donation_count, "disbursements": 0},
        "quarantined": {"funds": 0, "grants": 0, "donations": 0, "payouts": 0},
        "reasons": {},
        "balances": {code: balances[code] for code in sorted(balances)},
    }
