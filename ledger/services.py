"""grantbook 旧版业务辅助（initial workspace / main：半成品重构）。

基线的六个缺陷（编号与 TASK.md §10 对应）：
- D1 金额与时间校验宽松（字符串/小数/bool 当金额，无时区时间当 UTC）；
- D3 退款不校验上限；
- D4 拨款不校验剩余额度；
- D6 基金/捐赠列表逐行查库（N+1）；
- D8 基金余额只算 捐赠 − 支出，漏减退款；
（D2 幂等冲突、D5 关账拦截、D7 迁移清洗 在 views.py / importer.py 里。）
"""
import re
from datetime import datetime, timezone

from django.db.models import Sum

from .errors import ApiError
from .models import Disbursement, Donation, Fund, Refund
from .util import iso_z, local_period, parse_iso_tz

UTC = timezone.utc


def ref_of(body, name="external_ref"):
    if name not in body:
        raise ApiError(422, "字段 %s 必填" % name)
    value = body[name]
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        raise ApiError(422, "%s 必须为非空字符串，最长 64 个字符" % name)
    return value


def text_of(body, name, maxlen):
    if name not in body:
        raise ApiError(422, "字段 %s 必填" % name)
    value = body[name]
    if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
        raise ApiError(422, "%s 必须为非空字符串，最长 %d 个字符" % (name, maxlen))
    return value


def amount_of(body, name="amount_cents"):
    # D1：宽松转换——"100"、100.5、true 都会被当成整数
    if name not in body:
        raise ApiError(422, "字段 %s 必填" % name)
    value = body[name]
    if isinstance(value, bool):
        value = 1 if value else 0
    try:
        value = int(float(value))
    except (TypeError, ValueError):
        raise ApiError(422, "%s 必须为正整数" % name)
    if value <= 0:
        raise ApiError(422, "%s 必须为正整数" % name)
    return value


def time_of(body, name):
    # D1：不带时区的 ISO 时间按 UTC 直接收下
    if name not in body:
        raise ApiError(422, "字段 %s 必填" % name)
    value = body[name]
    if not isinstance(value, str) or not value.strip():
        raise ApiError(422, "%s 必须是包含时区的 ISO8601 时间" % name)
    parsed = parse_iso_tz(value)
    if parsed is None:
        try:
            naive = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            raise ApiError(422, "%s 必须是包含时区的 ISO8601 时间" % name)
        if naive.tzinfo is None:
            parsed = naive.replace(tzinfo=UTC)
        else:
            parsed = naive.astimezone(UTC)
    return parsed


def fund_payload(fund):
    """D6/D8：每个基金 4 条 SQL；余额 = 捐赠 − 支出（漏减退款）。"""
    donation = Donation.objects.filter(fund=fund).aggregate(t=Sum("amount_cents"))["t"] or 0
    count = Donation.objects.filter(fund=fund).count()
    refund = Refund.objects.filter(donation__fund=fund).aggregate(t=Sum("amount_cents"))["t"] or 0
    disbursement = Disbursement.objects.filter(grant__fund=fund).aggregate(t=Sum("amount_cents"))["t"] or 0
    return {
        "code": fund.code,
        "name": fund.name,
        "kind": fund.kind,
        "active": fund.active,
        "balance_cents": donation - disbursement,
        "donation_cents": donation,
        "refund_cents": refund,
        "disbursement_cents": disbursement,
        "donation_count": count,
    }


def donation_payload(donation, replayed):
    refunded = Refund.objects.filter(donation=donation).aggregate(t=Sum("amount_cents"))["t"] or 0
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


def refund_payload(refund, replayed):
    total = Refund.objects.filter(donation_id=refund.donation_id).aggregate(t=Sum("amount_cents"))["t"] or 0
    donation = refund.donation
    return {
        "id": refund.id,
        "external_ref": refund.external_ref,
        "donation_id": refund.donation_id,
        "amount_cents": refund.amount_cents,
        "refunded_at": iso_z(refund.refunded_at),
        "replayed": replayed,
        "refunded_total_cents": total,
        "net_cents": donation.amount_cents - total,
    }


def disbursement_payload(disbursement, replayed):
    grant = disbursement.grant
    spent = Disbursement.objects.filter(grant=grant).aggregate(t=Sum("amount_cents"))["t"] or 0
    return {
        "id": disbursement.id,
        "external_ref": disbursement.external_ref,
        "grant_code": grant.code,
        "amount_cents": disbursement.amount_cents,
        "paid_at": iso_z(disbursement.paid_at),
        "replayed": replayed,
        "remaining_cents": grant.awarded_cents - spent,
    }
