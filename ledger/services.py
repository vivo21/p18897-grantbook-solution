"""grantbook 业务服务层（alt-ref：与 solution-ref 机制不同的第二正确实现）。

差异点：
- 并发互斥用 PostgreSQL 事务级咨询锁 pg_advisory_xact_lock（按幂等键 / 基金 / 拨款项目 / 会计期间），
  不做 select_for_update 行锁；
- 余额、累计与关账快照用 Django ORM 聚合 + Python 汇总，不写裸 SQL；
- 幂等检查在咨询锁内完成，唯一约束只作最后兜底。

外部契约（状态码、响应体、错误文案、顺序）与 solution-ref 完全一致。
"""
import re
from datetime import timezone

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
# 校验（与 TASK.md §6 文案逐字一致）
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


def _advisory_lock(key):
    """事务级咨询锁：同 key 的并发事务在此排队，提交/回滚自动释放。"""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])


def _period_closed(period):
    return PeriodClose.objects.filter(period=period).exists()


def _int_or_zero(value):
    return int(value) if value is not None else 0


# --------------------------------------------------------------------------- #
# 查询：基金
# --------------------------------------------------------------------------- #
def _ledger_aggregate(fund_ids=None):
    qs = LedgerEntry.objects.all()
    if fund_ids is not None:
        qs = qs.filter(fund_id__in=list(fund_ids))
    rows = qs.values("fund_id", "kind").annotate(t=Sum("amount_cents"))
    agg = {}
    for row in rows:
        agg.setdefault(row["fund_id"], {})[row["kind"]] = _int_or_zero(row["t"])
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
    return _fund_payload(fund, _ledger_aggregate([fund.id]), _donation_counts([fund.id]))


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
    return _int_or_zero(
        Refund.objects.filter(donation_id=donation_id).aggregate(t=Sum("amount_cents"))["t"]
    )


def _donation_replay(existing, fund_code, donor_name, amount_cents, received_at):
    same = (
        existing.fund.code == fund_code
        and existing.donor_name == donor_name
        and existing.amount_cents == amount_cents
        and _same_instant(existing.received_at, received_at)
    )
    if not same:
        raise ApiError(409, "幂等键已被不同请求使用")
    return _donation_payload(existing, True, _refunded_total(existing.id)), 200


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
        _advisory_lock("don:" + ref)
        existing = Donation.objects.select_related("fund").filter(external_ref=ref).first()
        if existing is not None:
            return _donation_replay(existing, fund_code, donor_name, amount_cents, received_at)
        fund = Fund.objects.filter(code=fund_code).first()
        if fund is None:
            raise ApiError(422, "基金不存在")
        if not fund.active:
            raise ApiError(422, "基金已停用")
        _advisory_lock("period:" + period)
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
        refunds = {row["donation_id"]: _int_or_zero(row["t"]) for row in rows}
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
        _advisory_lock("refund:" + ref)
        donation = Donation.objects.select_related("fund").filter(id=donation_id).first()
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
        # 同一基金下的退款串行化（不同 reference 也不得合计超退）
        _advisory_lock("fund:" + donation.fund.code)
        _advisory_lock("period:" + period)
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
    return _refund_payload(refund, False, total_before + amount_cents, donation.amount_cents), 201


# --------------------------------------------------------------------------- #
# 拨款
# --------------------------------------------------------------------------- #
def _grant_spent(grant_id):
    return _int_or_zero(
        Disbursement.objects.filter(grant_id=grant_id).aggregate(t=Sum("amount_cents"))["t"]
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
        _advisory_lock("disb:" + ref)
        grant = Grant.objects.filter(code=grant_code).first()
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
            return _disbursement_payload(
                existing, grant.code, True, grant.awarded_cents - _grant_spent(grant.id)
            ), 200
        # 同一拨款项目的支出串行化（不同 reference 也不得合计超授予额）
        _advisory_lock("grant:" + grant.code)
        _advisory_lock("period:" + period)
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
        _advisory_lock("period:" + period)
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

        funds = list(Fund.objects.all().order_by("code"))
        closing = {
            row["fund_id"]: _int_or_zero(row["t"])
            for row in LedgerEntry.objects.filter(period__lte=period)
            .values("fund_id")
            .annotate(t=Sum("amount_cents"))
        }
        per_kind = {}
        for row in (
            LedgerEntry.objects.filter(period=period)
            .values("fund_id", "kind")
            .annotate(t=Sum("amount_cents"))
        ):
            per_kind[(row["fund_id"], row["kind"])] = _int_or_zero(row["t"])

        to_create = []
        snapshots = []
        for fund in funds:
            donation = per_kind.get((fund.id, "donation"), 0)
            refund = -per_kind.get((fund.id, "refund"), 0)
            disbursement = -per_kind.get((fund.id, "disbursement"), 0)
            closing_balance = closing.get(fund.id, 0)
            to_create.append(
                PeriodClose(
                    period=period,
                    fund=fund,
                    closing_balance_cents=closing_balance,
                    donation_cents=donation,
                    refund_cents=refund,
                    disbursement_cents=disbursement,
                )
            )
            snapshots.append(_snapshot(fund.code, closing_balance, donation, refund, disbursement))
        PeriodClose.objects.bulk_create(to_create)
    return {"period": period, "replayed": False, "snapshots": snapshots}, 201
