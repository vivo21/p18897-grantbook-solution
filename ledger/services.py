"""grantbook 业务服务层（solution-ref）。

并发口径：
- 所有写操作先锁目标 Fund 行（select_for_update），与关账（锁全部 Fund 行）串行化；
- 幂等键 external_ref 由唯一约束兜底，冲突时回读并比较指纹；
- 台账与业务表在同一事务内写入，余额只从 ledgerentry 汇总。
"""
import re
from datetime import datetime, timezone

from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Sum

from .errors import ApiError
from .models import (
    Disbursement,
    Donation,
    Fund,
    Grant,
    LedgerEntry,
    PeriodClose,
    Refund,
)
from .util import iso_z, local_period, parse_iso_tz

UTC = timezone.utc
_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


# --------------------------------------------------------------------------- #
# 校验
# --------------------------------------------------------------------------- #
def _field(body, name):
    if name not in body:
        raise ApiError(422, "字段 %s 必填" % name)
    return body[name]


def _check_ref(body, name):
    value = _field(body, name)
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        raise ApiError(422, "%s 必须为非空字符串，最长 64 个字符" % name)
    return value


def _check_text(body, name, maxlen):
    value = _field(body, name)
    if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
        raise ApiError(422, "%s 必须为非空字符串，最长 %d 个字符" % (name, maxlen))
    return value


def _check_amount(body, name="amount_cents"):
    value = _field(body, name)
    # 金额是 PostgreSQL bigint 列：1..9223372036854775807（2**63-1）；越界是 422 而不是 DB 异常
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value <= 0
        or value > 9223372036854775807
    ):
        raise ApiError(422, "%s 必须为正整数" % name)
    return value


def _check_time(body, name):
    value = _field(body, name)
    parsed = parse_iso_tz(value) if isinstance(value, str) else None
    if parsed is None:
        raise ApiError(422, "%s 必须是包含时区的 ISO8601 时间" % name)
    return parsed


def _same_instant(stored, incoming):
    return stored.astimezone(UTC) == incoming.astimezone(UTC)


def _period_closed(period):
    return PeriodClose.objects.filter(period=period).exists()


# --------------------------------------------------------------------------- #
# 查询：基金
# --------------------------------------------------------------------------- #
def _ledger_aggregate(fund_ids=None):
    """一次查询拿到每个 (fund, kind) 的台账合计。"""
    with connection.cursor() as cur:
        if fund_ids is None:
            cur.execute(
                "SELECT fund_id, kind, COALESCE(SUM(amount_cents), 0) "
                "FROM ledger_ledgerentry GROUP BY fund_id, kind"
            )
        else:
            cur.execute(
                "SELECT fund_id, kind, COALESCE(SUM(amount_cents), 0) "
                "FROM ledger_ledgerentry WHERE fund_id = ANY(%s) GROUP BY fund_id, kind",
                [list(fund_ids)],
            )
        agg = {}
        for fund_id, kind, total in cur.fetchall():
            agg.setdefault(fund_id, {})[kind] = int(total)
    return agg


def _donation_counts(fund_ids):
    counts = {}
    if not fund_ids:
        return counts
    rows = (
        Donation.objects.filter(fund_id__in=list(fund_ids))
        .values("fund_id")
        .annotate(c=Count("id"))
    )
    for row in rows:
        counts[row["fund_id"]] = row["c"]
    return counts


def _fund_payload(fund, agg, counts):
    totals = agg.get(fund.id, {})
    donation = totals.get("donation", 0)
    refund = -totals.get("refund", 0)
    disbursement = -totals.get("disbursement", 0)
    return {
        "code": fund.code,
        "name": fund.name,
        "kind": fund.kind,
        "active": fund.active,
        "balance_cents": donation - refund - disbursement,
        "donation_cents": donation,
        "refund_cents": refund,
        "disbursement_cents": disbursement,
        "donation_count": counts.get(fund.id, 0),
    }


def list_funds(active=None):
    qs = Fund.objects.all().order_by("code")
    if active is not None:
        qs = qs.filter(active=active)
    funds = list(qs)
    ids = [f.id for f in funds]
    agg = _ledger_aggregate(ids)
    counts = _donation_counts(ids)
    return [_fund_payload(f, agg, counts) for f in funds]


def get_fund(code):
    fund = Fund.objects.filter(code=code).first()
    if fund is None:
        raise ApiError(404, "基金不存在")
    agg = _ledger_aggregate([fund.id])
    counts = _donation_counts([fund.id])
    return _fund_payload(fund, agg, counts)


# --------------------------------------------------------------------------- #
# 查询：捐赠
# --------------------------------------------------------------------------- #
def _donation_payload(donation, replayed, refunded):
    return {
        "id": donation.id,
        "external_ref": donation.external_ref,
        "fund_code": donation.fund.code,
        "donor_name": donation.donor_name,
        "amount_cents": donation.amount_cents,
        "received_at": iso_z(donation.received_at),
        "replayed": replayed,
        "refunded_cents": refunded,
        "net_cents": donation.amount_cents - refunded,
    }


def _refunded_total(donation_id):
    return Refund.objects.filter(donation_id=donation_id).aggregate(t=Sum("amount_cents"))["t"] or 0


def _donation_replay(existing, fund_code, donor_name, amount_cents, received_at):
    same = (
        existing.fund.code == fund_code
        and existing.donor_name == donor_name
        and existing.amount_cents == amount_cents
        and _same_instant(existing.received_at, received_at)
    )
    if not same:
        raise ApiError(409, "幂等键已被不同请求使用")
    refunded = _refunded_total(existing.id)
    return _donation_payload(existing, True, refunded), 200


def create_donation(body):
    ref = _check_ref(body, "external_ref")
    fund_code = _field(body, "fund_code")
    if not isinstance(fund_code, str) or not fund_code.strip():
        raise ApiError(422, "fund_code 必须为非空字符串")
    donor_name = _check_text(body, "donor_name", 100)
    amount_cents = _check_amount(body)
    received_at = _check_time(body, "received_at")
    period = local_period(received_at)

    with transaction.atomic():
        existing = Donation.objects.select_related("fund").filter(external_ref=ref).first()
        if existing is not None:
            return _donation_replay(existing, fund_code, donor_name, amount_cents, received_at)

        # 锁基金行：与关账（锁全部基金行）以及同基金写入串行化
        fund = Fund.objects.select_for_update().filter(code=fund_code).first()
        if fund is None:
            raise ApiError(422, "基金不存在")
        if not fund.active:
            raise ApiError(422, "基金已停用")

        existing = Donation.objects.select_related("fund").filter(external_ref=ref).first()
        if existing is not None:
            return _donation_replay(existing, fund_code, donor_name, amount_cents, received_at)

        if _period_closed(period):
            raise ApiError(422, "会计期间已关账")
        try:
            with transaction.atomic():
                donation = Donation.objects.create(
                    external_ref=ref,
                    fund=fund,
                    donor_name=donor_name,
                    amount_cents=amount_cents,
                    received_at=received_at,
                )
        except IntegrityError:
            # 同 ref 不同基金的并发竞争走唯一约束兜底
            existing = Donation.objects.select_related("fund").filter(external_ref=ref).first()
            if existing is None:
                raise
            return _donation_replay(existing, fund_code, donor_name, amount_cents, received_at)
        LedgerEntry.objects.create(
            fund=fund,
            kind="donation",
            amount_cents=amount_cents,
            ref=ref,
            occurred_at=received_at,
            period=period,
        )
    return _donation_payload(donation, False, 0), 201


def list_donations(fund_code, page, page_size):
    qs = Donation.objects.select_related("fund").all()
    if fund_code is not None:
        qs = qs.filter(fund__code=fund_code)
    total = qs.count()
    items = list(qs.order_by("-received_at", "-id")[(page - 1) * page_size : page * page_size])
    ids = [d.id for d in items]
    refunds = {}
    if ids:
        rows = (
            Refund.objects.filter(donation_id__in=ids)
            .values("donation_id")
            .annotate(t=Sum("amount_cents"))
        )
        refunds = {row["donation_id"]: row["t"] for row in rows}
    payload = []
    for d in items:
        refunded = refunds.get(d.id, 0)
        payload.append(
            {
                "id": d.id,
                "external_ref": d.external_ref,
                "fund_code": d.fund.code,
                "donor_name": d.donor_name,
                "amount_cents": d.amount_cents,
                "received_at": iso_z(d.received_at),
                "refunded_cents": refunded,
                "net_cents": d.amount_cents - refunded,
            }
        )
    return {"items": payload, "total": total, "page": page, "page_size": page_size}


# --------------------------------------------------------------------------- #
# 退款
# --------------------------------------------------------------------------- #
def _refund_payload(refund, replayed, total_refunded, donation_amount):
    return {
        "id": refund.id,
        "external_ref": refund.external_ref,
        "donation_id": refund.donation_id,
        "amount_cents": refund.amount_cents,
        "refunded_at": iso_z(refund.refunded_at),
        "replayed": replayed,
        "refunded_total_cents": total_refunded,
        "net_cents": donation_amount - total_refunded,
    }


def create_refund(donation_id, body):
    ref = _check_ref(body, "external_ref")
    amount_cents = _check_amount(body)
    refunded_at = _check_time(body, "refunded_at")
    period = local_period(refunded_at)

    with transaction.atomic():
        donation = Donation.objects.filter(id=donation_id).first()
        if donation is None:
            raise ApiError(404, "捐赠不存在")
        # 先锁基金行（与关账串行），再锁捐赠行（与同捐赠退款串行）
        Fund.objects.select_for_update().filter(id=donation.fund_id).first()
        donation = Donation.objects.select_for_update().filter(id=donation_id).first()
        if donation is None:
            raise ApiError(404, "捐赠不存在")

        existing = Refund.objects.filter(external_ref=ref).first()
        if existing is not None:
            same = (
                existing.donation_id == donation.id
                and existing.amount_cents == amount_cents
                and _same_instant(existing.refunded_at, refunded_at)
            )
            if not same:
                raise ApiError(409, "幂等键已被不同请求使用")
            total = _refunded_total(donation.id)
            return _refund_payload(existing, True, total, donation.amount_cents), 200

        if _period_closed(period):
            raise ApiError(422, "会计期间已关账")
        total_before = _refunded_total(donation.id)
        if total_before + amount_cents > donation.amount_cents:
            raise ApiError(422, "退款金额超过可退余额")
        refund = Refund.objects.create(
            external_ref=ref,
            donation=donation,
            amount_cents=amount_cents,
            refunded_at=refunded_at,
        )
        LedgerEntry.objects.create(
            fund_id=donation.fund_id,
            kind="refund",
            amount_cents=-amount_cents,
            ref=ref,
            occurred_at=refunded_at,
            period=period,
        )
    total_after = total_before + amount_cents
    return _refund_payload(refund, False, total_after, donation.amount_cents), 201


# --------------------------------------------------------------------------- #
# 拨款
# --------------------------------------------------------------------------- #
def _grant_spent(grant_id):
    return (
        Disbursement.objects.filter(grant_id=grant_id).aggregate(t=Sum("amount_cents"))["t"] or 0
    )


def _disbursement_payload(disbursement, grant_code, replayed, remaining):
    return {
        "id": disbursement.id,
        "external_ref": disbursement.external_ref,
        "grant_code": grant_code,
        "amount_cents": disbursement.amount_cents,
        "paid_at": iso_z(disbursement.paid_at),
        "replayed": replayed,
        "remaining_cents": remaining,
    }


def create_disbursement(grant_code, body):
    ref = _check_ref(body, "external_ref")
    amount_cents = _check_amount(body)
    paid_at = _check_time(body, "paid_at")
    period = local_period(paid_at)

    with transaction.atomic():
        grant = Grant.objects.filter(code=grant_code).first()
        if grant is None:
            raise ApiError(404, "拨款项目不存在")
        Fund.objects.select_for_update().filter(id=grant.fund_id).first()
        grant = Grant.objects.select_for_update().filter(code=grant_code).first()
        if grant is None:
            raise ApiError(404, "拨款项目不存在")

        existing = Disbursement.objects.filter(external_ref=ref).first()
        if existing is not None:
            same = (
                existing.grant_id == grant.id
                and existing.amount_cents == amount_cents
                and _same_instant(existing.paid_at, paid_at)
            )
            if not same:
                raise ApiError(409, "幂等键已被不同请求使用")
            remaining = grant.awarded_cents - _grant_spent(grant.id)
            return _disbursement_payload(existing, grant.code, True, remaining), 200

        if _period_closed(period):
            raise ApiError(422, "会计期间已关账")
        if grant.status != "active":
            raise ApiError(422, "拨款已结项")
        remaining_before = grant.awarded_cents - _grant_spent(grant.id)
        if amount_cents > remaining_before:
            raise ApiError(422, "拨款金额超过可用额度")
        disbursement = Disbursement.objects.create(
            external_ref=ref,
            grant=grant,
            amount_cents=amount_cents,
            paid_at=paid_at,
        )
        LedgerEntry.objects.create(
            fund_id=grant.fund_id,
            kind="disbursement",
            amount_cents=-amount_cents,
            ref=ref,
            occurred_at=paid_at,
            period=period,
        )
    return _disbursement_payload(disbursement, grant.code, False, remaining_before - amount_cents), 201


# --------------------------------------------------------------------------- #
# 关账
# --------------------------------------------------------------------------- #
def _snapshot(fund_code, closing, donation, refund, disbursement):
    return {
        "fund_code": fund_code,
        "closing_balance_cents": int(closing),
        "donation_cents": int(donation),
        "refund_cents": int(refund),
        "disbursement_cents": int(disbursement),
    }


def close_period(period):
    if not isinstance(period, str) or not _PERIOD_RE.match(period):
        raise ApiError(422, "period 格式必须为 YYYY-MM")

    with transaction.atomic():
        funds = list(Fund.objects.select_for_update().order_by("code"))
        existing = list(PeriodClose.objects.select_related("fund").filter(period=period))
        if existing:
            existing.sort(key=lambda pc: pc.fund.code)
            return {
                "period": period,
                "replayed": True,
                "snapshots": [
                    _snapshot(
                        pc.fund.code,
                        pc.closing_balance_cents,
                        pc.donation_cents,
                        pc.refund_cents,
                        pc.disbursement_cents,
                    )
                    for pc in existing
                ],
            }, 200

        # 一次聚合，内存里按期间累计
        with connection.cursor() as cur:
            cur.execute(
                "SELECT fund_id, kind, period, COALESCE(SUM(amount_cents), 0) "
                "FROM ledger_ledgerentry GROUP BY fund_id, kind, period"
            )
            rows = cur.fetchall()
        per_fund = {}
        for fund_id, kind, row_period, total in rows:
            total = int(total)  # numeric SUM → Python int（累计可超过 int64）
            entry = per_fund.setdefault(fund_id, {"closing": 0, "donation": 0, "refund": 0, "disbursement": 0})
            if row_period <= period:
                entry["closing"] += total
            if row_period == period:
                if kind == "donation":
                    entry["donation"] += total
                elif kind == "refund":
                    entry["refund"] += -total
                elif kind == "disbursement":
                    entry["disbursement"] += -total

        to_create = []
        for fund in funds:
            data = per_fund.get(fund.id, {"closing": 0, "donation": 0, "refund": 0, "disbursement": 0})
            to_create.append(
                PeriodClose(
                    period=period,
                    fund=fund,
                    closing_balance_cents=data["closing"],
                    donation_cents=data["donation"],
                    refund_cents=data["refund"],
                    disbursement_cents=data["disbursement"],
                )
            )
        PeriodClose.objects.bulk_create(to_create)
        snapshots = [
            _snapshot(
                pc.fund.code,
                pc.closing_balance_cents,
                pc.donation_cents,
                pc.refund_cents,
                pc.disbursement_cents,
            )
            for pc in PeriodClose.objects.select_related("fund").filter(period=period).order_by("fund__code")
        ]
    return {"period": period, "replayed": False, "snapshots": snapshots}, 201
