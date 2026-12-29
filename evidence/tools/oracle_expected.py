#!/usr/bin/env python
"""独立 oracle：只读 legacy/legacy.sqlite3（标准库 sqlite3），按 TASK.md §6 的规则重算迁移报告。

与 ledger/importer.py 不共享代码；verifier 里的字面期望值（22/8/18/10、余额、20 类 reason 计数）
以本脚本输出为准人工核对后写死。用法：python evidence/tools/oracle_expected.py [legacy.sqlite3]
"""
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB = ROOT / "legacy" / "legacy.sqlite3"

FUND_KINDS = ("restricted", "unrestricted")
GRANT_STATUSES = ("active", "closed")
REASONS = [
    "bad_fund_field", "bad_fund_kind", "duplicate_fund_code",
    "bad_grant_field", "bad_grant_awarded", "bad_grant_status", "unknown_fund", "duplicate_grant_code",
    "bad_donation_ref", "bad_donor", "bad_amount", "non_positive_amount", "bad_timestamp",
    "donation_not_posted", "inactive_fund", "duplicate_donation_ref",
    "bad_payout_ref", "orphan_payout", "duplicate_payout_ref", "grant_closed", "over_awarded",
]


def s(value):
    if value is None:
        return ""
    return str(value).strip()


def parse_money(text):
    raw = s(text).replace("$", "").replace(",", "").strip()
    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()
    elif raw.startswith("-"):
        negative = True
        raw = raw[1:].strip()
    m = re.fullmatch(r"(\d+)(?:\.(\d{1,2}))?", raw)
    if not m:
        return None
    frac = ((m.group(2) or "") + "00")[:2]
    value = int(m.group(1)) * 100 + int(frac)
    return -value if negative else value


def parse_time(text):
    raw = s(text)
    if not raw:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=CST).astimezone(timezone.utc)
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}", raw):
        try:
            return datetime.strptime(raw.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=CST).astimezone(timezone.utc)
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def period_of(dt):
    local = dt.astimezone(CST)
    return "%04d-%02d" % (local.year, local.month)


def add(q, table, row_id, reason):
    q.append((table, row_id, reason))


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    try:
        funds_src = [dict(r) for r in con.execute("SELECT * FROM legacy_funds ORDER BY id")]
        grants_src = [dict(r) for r in con.execute("SELECT * FROM legacy_grants ORDER BY id")]
        dons_src = [dict(r) for r in con.execute("SELECT * FROM legacy_donations ORDER BY id")]
        pays_src = [dict(r) for r in con.execute("SELECT * FROM legacy_payouts ORDER BY id")]
    finally:
        con.close()

    issues = []
    funds = {}
    for r in funds_src:
        code, name, kind = s(r["code"]), s(r["name"]), s(r["kind"])
        if not code or len(code) > 32 or not name or len(name) > 100:
            add(issues, "legacy_funds", r["id"], "bad_fund_field")
        elif kind not in FUND_KINDS:
            add(issues, "legacy_funds", r["id"], "bad_fund_kind")
        elif code in funds:
            add(issues, "legacy_funds", r["id"], "duplicate_fund_code")
        else:
            funds[code] = {"name": name, "kind": kind, "active": bool(r["active"])}

    grants = {}
    for r in grants_src:
        code, fcode, status = s(r["code"]), s(r["fund_code"]), s(r["status"])
        awarded = r["awarded_cents"]
        if not code or len(code) > 32:
            add(issues, "legacy_grants", r["id"], "bad_grant_field")
        elif not isinstance(awarded, int) or isinstance(awarded, bool) or awarded <= 0:
            add(issues, "legacy_grants", r["id"], "bad_grant_awarded")
        elif status not in GRANT_STATUSES:
            add(issues, "legacy_grants", r["id"], "bad_grant_status")
        elif fcode not in funds:
            add(issues, "legacy_grants", r["id"], "unknown_fund")
        elif code in grants:
            add(issues, "legacy_grants", r["id"], "duplicate_grant_code")
        else:
            grants[code] = {"fund": fcode, "awarded": awarded, "status": status}

    don_candidates = []
    for r in dons_src:
        ref, fcode, donor, state = s(r["ext_ref"]), s(r["fund_code"]), s(r["donor"]), s(r["state"])
        cents = parse_money(r["amount_text"])
        when = parse_time(r["received_text"])
        if not ref or len(ref) > 64:
            add(issues, "legacy_donations", r["id"], "bad_donation_ref")
        elif not donor or len(donor) > 100:
            add(issues, "legacy_donations", r["id"], "bad_donor")
        elif cents is None:
            add(issues, "legacy_donations", r["id"], "bad_amount")
        elif cents <= 0:
            add(issues, "legacy_donations", r["id"], "non_positive_amount")
        elif when is None:
            add(issues, "legacy_donations", r["id"], "bad_timestamp")
        elif state != "posted":
            add(issues, "legacy_donations", r["id"], "donation_not_posted")
        elif fcode not in funds:
            add(issues, "legacy_donations", r["id"], "unknown_fund")
        elif not funds[fcode]["active"]:
            add(issues, "legacy_donations", r["id"], "inactive_fund")
        else:
            don_candidates.append({"id": r["id"], "ref": ref, "fund": fcode, "donor": donor,
                                   "cents": cents, "when": when})

    kept_dons = []
    seen = set()
    for c in sorted(don_candidates, key=lambda x: (x["when"], x["id"])):
        if c["ref"] in seen:
            add(issues, "legacy_donations", c["id"], "duplicate_donation_ref")
        else:
            seen.add(c["ref"])
            kept_dons.append(c)

    pay_candidates = []
    for r in pays_src:
        ref, gcode = s(r["ext_ref"]), s(r["grant_code"])
        amount = r["amount_cents"]
        when = parse_time(r["paid_text"])
        if not ref or len(ref) > 64:
            add(issues, "legacy_payouts", r["id"], "bad_payout_ref")
        elif not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            add(issues, "legacy_payouts", r["id"], "non_positive_amount")
        elif when is None:
            add(issues, "legacy_payouts", r["id"], "bad_timestamp")
        elif gcode not in grants:
            add(issues, "legacy_payouts", r["id"], "orphan_payout")
        else:
            pay_candidates.append({"id": r["id"], "ref": ref, "grant": gcode, "amount": amount, "when": when})

    deduped = []
    seen = set()
    for c in sorted(pay_candidates, key=lambda x: (x["when"], x["id"])):
        if c["ref"] in seen:
            add(issues, "legacy_payouts", c["id"], "duplicate_payout_ref")
        else:
            seen.add(c["ref"])
            deduped.append(c)

    spent = {}
    kept_pays = []
    for c in deduped:
        g = grants[c["grant"]]
        if g["status"] != "active":
            add(issues, "legacy_payouts", c["id"], "grant_closed")
            continue
        if spent.get(c["grant"], 0) + c["amount"] > g["awarded"]:
            add(issues, "legacy_payouts", c["id"], "over_awarded")
            continue
        spent[c["grant"]] = spent.get(c["grant"], 0) + c["amount"]
        kept_pays.append(c)

    reasons = {}
    quarantined = {"funds": 0, "grants": 0, "donations": 0, "payouts": 0}
    table_key = {"legacy_funds": "funds", "legacy_grants": "grants",
                 "legacy_donations": "donations", "legacy_payouts": "payouts"}
    for table, row_id, reason in issues:
        quarantined[table_key[table]] += 1
        reasons[reason] = reasons.get(reason, 0) + 1

    balances = {code: 0 for code in funds}
    for c in kept_dons:
        balances[c["fund"]] += c["cents"]
    for c in kept_pays:
        balances[grants[c["grant"]]["fund"]] -= c["amount"]

    report = {
        "legacy_counts": {"funds": len(funds_src), "donations": len(dons_src),
                          "grants": len(grants_src), "payouts": len(pays_src)},
        "imported": {"funds": len(funds), "grants": len(grants),
                     "donations": len(kept_dons), "disbursements": len(kept_pays)},
        "quarantined": quarantined,
        "reasons": {k: reasons[k] for k in sorted(reasons)},
        "balances": {k: balances[k] for k in sorted(balances)},
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=1))


if __name__ == "__main__":
    main()
