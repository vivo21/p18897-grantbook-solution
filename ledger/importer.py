"""legacy SQLite → PostgreSQL 数据迁移（solution-ref，规则见 TASK.md §6）。

导入是「重建式」的：清空目标域表后按固定规则全量导入，重复执行结果一致。
任何不合格的旧行都进 ImportIssue（带 reason），不进入业务表。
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
from .util import local_period, parse_legacy_money, parse_legacy_timestamp

FUND_KINDS = {"restricted", "unrestricted"}
GRANT_STATUSES = {"active", "closed"}

TABLES = ["legacy_funds", "legacy_donations", "legacy_grants", "legacy_payouts"]


class _Collector:
    def __init__(self):
        self.issues = []
        self.reasons = {}

    def add(self, table, row_id, reason, detail, raw):
        self.issues.append(
            ImportIssue(
                source_table=table,
                source_row_id=row_id,
                reason=reason,
                detail=detail,
                raw_json=json.dumps(list(raw), ensure_ascii=False),
            )
        )
        self.reasons[reason] = self.reasons.get(reason, 0) + 1

    def quarantined(self, table):
        return sum(1 for i in self.issues if i.source_table == table)


def _clean(value):
    return (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value).strip())


def run(legacy_path):
    conn = sqlite3.connect(legacy_path)
    try:
        fund_rows = conn.execute(
            "SELECT id, code, name, kind, active FROM legacy_funds ORDER BY id"
        ).fetchall()
        grant_rows = conn.execute(
            "SELECT id, code, fund_code, awarded_cents, status FROM legacy_grants ORDER BY id"
        ).fetchall()
        donation_rows = conn.execute(
            "SELECT id, ext_ref, fund_code, donor, amount_text, received_text, state "
            "FROM legacy_donations ORDER BY id"
        ).fetchall()
        payout_rows = conn.execute(
            "SELECT id, ext_ref, grant_code, amount_cents, paid_text FROM legacy_payouts ORDER BY id"
        ).fetchall()
    finally:
        conn.close()

    collector = _Collector()

    with transaction.atomic():
        # 重建式导入：先清空目标域表（子表在前）
        for model in (PeriodClose, LedgerEntry, Refund, Disbursement, Donation, Grant, Fund, ImportIssue):
            model.objects.all().delete()

        # ---------------- 基金 ----------------
        fund_map = {}
        for row in fund_rows:
            row_id, code, name, kind, active = row
            code, name, kind = _clean(code), _clean(name), _clean(kind)
            if not code or len(code) > 32 or not name or len(name) > 100:
                collector.add("legacy_funds", row_id, "bad_fund_field", "基金编码或名称不合法", row)
                continue
            if kind not in FUND_KINDS:
                collector.add("legacy_funds", row_id, "bad_fund_kind", "基金类型不在 restricted/unrestricted 内", row)
                continue
            if code in fund_map:
                collector.add("legacy_funds", row_id, "duplicate_fund_code", "基金编码重复，保留最小 id", row)
                continue
            fund = Fund.objects.create(code=code, name=name, kind=kind, active=bool(active))
            fund_map[code] = fund

        # ---------------- 拨款项目 ----------------
        grant_map = {}
        for row in grant_rows:
            row_id, code, fund_code, awarded, status = row
            code, fund_code, status = _clean(code), _clean(fund_code), _clean(status)
            if not code or len(code) > 32:
                collector.add("legacy_grants", row_id, "bad_grant_field", "拨款编码不合法", row)
                continue
            if not isinstance(awarded, int) or isinstance(awarded, bool) or awarded <= 0:
                collector.add("legacy_grants", row_id, "bad_grant_awarded", "授予金额不是正整数", row)
                continue
            if status not in GRANT_STATUSES:
                collector.add("legacy_grants", row_id, "bad_grant_status", "拨款状态不在 active/closed 内", row)
                continue
            if fund_code not in fund_map:
                collector.add("legacy_grants", row_id, "unknown_fund", "基金不存在或未导入", row)
                continue
            if code in grant_map:
                collector.add("legacy_grants", row_id, "duplicate_grant_code", "拨款编码重复，保留最小 id", row)
                continue
            grant = Grant.objects.create(
                code=code, fund=fund_map[fund_code], awarded_cents=awarded, status=status
            )
            grant_map[code] = grant

        # ---------------- 捐赠 ----------------
        donation_candidates = []
        for row in donation_rows:
            row_id, ext_ref, fund_code, donor, amount_text, received_text, state = row
            ref, fund_code, donor_s, state_s = (
                _clean(ext_ref),
                _clean(fund_code),
                _clean(donor),
                _clean(state),
            )
            if not ref or len(ref) > 64:
                collector.add("legacy_donations", row_id, "bad_donation_ref", "外部编号不合法", row)
                continue
            if not donor_s or len(donor_s) > 100:
                collector.add("legacy_donations", row_id, "bad_donor", "捐赠人不合法", row)
                continue
            cents = parse_legacy_money(amount_text)
            if cents is None:
                collector.add("legacy_donations", row_id, "bad_amount", "金额文本无法解析", row)
                continue
            if cents <= 0:
                collector.add("legacy_donations", row_id, "non_positive_amount", "金额必须为正", row)
                continue
            received_at = parse_legacy_timestamp(received_text)
            if received_at is None:
                collector.add("legacy_donations", row_id, "bad_timestamp", "时间文本无法解析", row)
                continue
            if state_s != "posted":
                collector.add("legacy_donations", row_id, "donation_not_posted", "状态不是 posted", row)
                continue
            if fund_code not in fund_map:
                collector.add("legacy_donations", row_id, "unknown_fund", "基金不存在或未导入", row)
                continue
            if not fund_map[fund_code].active:
                collector.add("legacy_donations", row_id, "inactive_fund", "基金已停用", row)
                continue
            donation_candidates.append(
                {
                    "source_id": row_id,
                    "ref": ref,
                    "fund_code": fund_code,
                    "donor": donor_s,
                    "amount_cents": cents,
                    "received_at": received_at,
                    "raw": row,
                }
            )

        # 同一 external_ref 只保留 (received_at, source_id) 最小的一条
        kept_donations = {}
        for cand in sorted(donation_candidates, key=lambda c: (c["received_at"], c["source_id"])):
            if cand["ref"] in kept_donations:
                collector.add(
                    "legacy_donations",
                    cand["source_id"],
                    "duplicate_donation_ref",
                    "外部编号重复，保留发生时间最早的一条",
                    cand["raw"],
                )
                continue
            kept_donations[cand["ref"]] = cand

        kept_donation_list = sorted(kept_donations.values(), key=lambda c: c["source_id"])
        donation_objs = [
            Donation(
                external_ref=c["ref"],
                fund=fund_map[c["fund_code"]],
                donor_name=c["donor"],
                amount_cents=c["amount_cents"],
                received_at=c["received_at"],
            )
            for c in kept_donation_list
        ]
        Donation.objects.bulk_create(donation_objs)
        LedgerEntry.objects.bulk_create(
            [
                LedgerEntry(
                    fund=fund_map[c["fund_code"]],
                    kind="donation",
                    amount_cents=c["amount_cents"],
                    ref=c["ref"],
                    occurred_at=c["received_at"],
                    period=local_period(c["received_at"]),
                )
                for c in kept_donation_list
            ]
        )

        # ---------------- 拨款支出 ----------------
        payout_candidates = []
        for row in payout_rows:
            row_id, ext_ref, grant_code, amount_cents, paid_text = row
            ref, grant_code = _clean(ext_ref), _clean(grant_code)
            if not ref or len(ref) > 64:
                collector.add("legacy_payouts", row_id, "bad_payout_ref", "外部编号不合法", row)
                continue
            if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents <= 0:
                collector.add("legacy_payouts", row_id, "non_positive_amount", "金额必须为正整数", row)
                continue
            paid_at = parse_legacy_timestamp(paid_text)
            if paid_at is None:
                collector.add("legacy_payouts", row_id, "bad_timestamp", "时间文本无法解析", row)
                continue
            if grant_code not in grant_map:
                collector.add("legacy_payouts", row_id, "orphan_payout", "拨款项目不存在或未导入", row)
                continue
            payout_candidates.append(
                {
                    "source_id": row_id,
                    "ref": ref,
                    "grant_code": grant_code,
                    "amount_cents": amount_cents,
                    "paid_at": paid_at,
                    "raw": row,
                }
            )

        # 同一 external_ref 只保留 (paid_at, source_id) 最小的一条
        deduped = []
        seen_refs = set()
        for cand in sorted(payout_candidates, key=lambda c: (c["paid_at"], c["source_id"])):
            if cand["ref"] in seen_refs:
                collector.add(
                    "legacy_payouts",
                    cand["source_id"],
                    "duplicate_payout_ref",
                    "外部编号重复，保留支付时间最早的一条",
                    cand["raw"],
                )
                continue
            seen_refs.add(cand["ref"])
            deduped.append(cand)

        running = {}
        kept_payouts = []
        for cand in deduped:  # 已按 (paid_at, source_id) 排序
            grant = grant_map[cand["grant_code"]]
            if grant.status != "active":
                collector.add("legacy_payouts", cand["source_id"], "grant_closed", "拨款项目不是 active", cand["raw"])
                continue
            spent = running.get(grant.code, 0)
            if spent + cand["amount_cents"] > grant.awarded_cents:
                collector.add(
                    "legacy_payouts", cand["source_id"], "over_awarded", "累计支出超过授予金额", cand["raw"]
                )
                continue
            running[grant.code] = spent + cand["amount_cents"]
            kept_payouts.append(cand)

        Disbursement.objects.bulk_create(
            [
                Disbursement(
                    external_ref=c["ref"],
                    grant=grant_map[c["grant_code"]],
                    amount_cents=c["amount_cents"],
                    paid_at=c["paid_at"],
                )
                for c in kept_payouts
            ]
        )
        LedgerEntry.objects.bulk_create(
            [
                LedgerEntry(
                    fund=grant_map[c["grant_code"]].fund,
                    kind="disbursement",
                    amount_cents=-c["amount_cents"],
                    ref=c["ref"],
                    occurred_at=c["paid_at"],
                    period=local_period(c["paid_at"]),
                )
                for c in kept_payouts
            ]
        )

        ImportIssue.objects.bulk_create(collector.issues)

    # ---------------- 报告 ----------------
    balances = {code: 0 for code in fund_map}
    for c in kept_donation_list:
        balances[c["fund_code"]] += c["amount_cents"]
    for c in kept_payouts:
        balances[grant_map[c["grant_code"]].fund.code] -= c["amount_cents"]

    return {
        "legacy_counts": {
            "funds": len(fund_rows),
            "donations": len(donation_rows),
            "grants": len(grant_rows),
            "payouts": len(payout_rows),
        },
        "imported": {
            "funds": len(fund_map),
            "grants": len(grant_map),
            "donations": len(kept_donation_list),
            "disbursements": len(kept_payouts),
        },
        "quarantined": {
            "funds": collector.quarantined("legacy_funds"),
            "grants": collector.quarantined("legacy_grants"),
            "donations": collector.quarantined("legacy_donations"),
            "payouts": collector.quarantined("legacy_payouts"),
        },
        "reasons": dict(sorted(collector.reasons.items())),
        "balances": {code: balances[code] for code in sorted(balances)},
    }
