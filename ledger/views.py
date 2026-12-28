"""grantbook 接口层（initial workspace / main：半成品重构的胖视图）。

这里的实现能跑、接口形状大体在，但带着 TASK.md §9 列出的缺陷：
- D2 幂等只做「存在即返回」，同引用不同载荷不回 409；
- D5 关账只写快照、不拦截已关账期间的三类写入，且快照口径是全部历史；
- D6 列表 N+1；
其余 D1/D3/D4/D8 在 services.py，D7 在 importer.py。
"""
import csv
import io
import json
import re
from datetime import date, datetime, time, timedelta, timezone

from django.db import connection, transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse

from . import services
from .errors import ApiError
from .models import Disbursement, Donation, Fund, Grant, LedgerEntry, PeriodClose, Refund
from .util import CST, iso_z, local_day_end_utc, local_day_start_utc, local_period

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_KIND_LABELS = {"donation": "捐赠", "refund": "退款", "disbursement": "拨款"}


def json_not_found(request, exception=None):
    return JsonResponse({"detail": "接口不存在"}, status=404)


def json_bad_request(request, exception=None):
    return JsonResponse({"detail": "请求无效"}, status=400)


def json_server_error(request):
    return JsonResponse({"detail": "服务器内部错误"}, status=500)


def _method_not_allowed():
    return JsonResponse({"detail": "方法不允许"}, status=405)


def _api(view):
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except ApiError as exc:
            return JsonResponse({"detail": exc.detail}, status=exc.status)

    wrapper.__name__ = view.__name__
    return wrapper


def _json_object(request):
    if not request.body:
        raise ApiError(400, "请求体不是有效的 JSON")
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "请求体不是有效的 JSON")
    if not isinstance(data, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    return data


def _int_param(request, name, default, low, high, message):
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return default
    if not re.fullmatch(r"-?\d+", raw):
        raise ApiError(422, message)
    value = int(raw)
    if value < low or (high is not None and value > high):
        raise ApiError(422, message)
    return value


# page 上界（10^12）与 page_size ≤ 100 保证 (page-1)*page_size 远小于 PostgreSQL OFFSET 的 int64 上限
_PAGE_MAX = 10 ** 12


@_api
def health(request):
    if request.method != "GET":
        return _method_not_allowed()
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "postgres"})


@_api
def funds_list(request):
    if request.method != "GET":
        return _method_not_allowed()
    active = None
    raw = request.GET.get("active")
    if raw is not None:
        if raw == "true":
            active = True
        elif raw == "false":
            active = False
        else:
            raise ApiError(422, "active 必须是 true 或 false")
    qs = Fund.objects.all().order_by("code")
    if active is not None:
        qs = qs.filter(active=active)
    items = [services.fund_payload(f) for f in qs]  # D6：逐基金查库
    return JsonResponse({"items": items, "total": len(items)})


@_api
def fund_detail(request, fund_code):
    if request.method != "GET":
        return _method_not_allowed()
    fund = Fund.objects.filter(code=fund_code).first()
    if fund is None:
        raise ApiError(404, "基金不存在")
    return JsonResponse(services.fund_payload(fund))


@_api
def donations_collection(request):
    if request.method == "GET":
        page = _int_param(request, "page", 1, 1, _PAGE_MAX, "page 必须为正整数")
        page_size = _int_param(request, "page_size", 20, 1, 100, "page_size 必须在 1 到 100 之间")
        fund_code = request.GET.get("fund_code")
        if fund_code == "":
            fund_code = None
        qs = Donation.objects.select_related("fund").all()
        if fund_code is not None:
            qs = qs.filter(fund__code=fund_code)
        total = qs.count()
        rows = list(qs.order_by("-received_at", "-id")[(page - 1) * page_size : page * page_size])
        items = []
        for d in rows:
            refunded = Refund.objects.filter(donation_id=d.id).aggregate(t=Sum("amount_cents"))["t"] or 0  # D6
            items.append(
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
        return JsonResponse({"items": items, "total": total, "page": page, "page_size": page_size})
    if request.method == "POST":
        body = _json_object(request)
        ref = services.ref_of(body, "external_ref")
        fund_code = body.get("fund_code")
        if not isinstance(fund_code, str) or not fund_code.strip():
            raise ApiError(422, "fund_code 必须为非空字符串")
        donor = services.text_of(body, "donor_name", 100)
        amount = services.amount_of(body)
        received_at = services.time_of(body, "received_at")
        with transaction.atomic():
            existing = Donation.objects.select_related("fund").filter(external_ref=ref).first()
            if existing is not None:
                # D2：不比较载荷，一律当重放
                return JsonResponse(services.donation_payload(existing, True), status=200)
            fund = Fund.objects.filter(code=fund_code).first()
            if fund is None:
                raise ApiError(422, "基金不存在")
            if not fund.active:
                raise ApiError(422, "基金已停用")
            donation = Donation.objects.create(
                external_ref=ref,
                fund=fund,
                donor_name=donor,
                amount_cents=amount,
                received_at=received_at,
            )
            LedgerEntry.objects.create(
                fund=fund,
                kind="donation",
                amount_cents=amount,
                ref=ref,
                occurred_at=received_at,
                period=local_period(received_at),
            )
        return JsonResponse(services.donation_payload(donation, False), status=201)
    return _method_not_allowed()


@_api
def donation_refund(request, donation_id):
    if request.method != "POST":
        return _method_not_allowed()
    body = _json_object(request)
    ref = services.ref_of(body, "external_ref")
    amount = services.amount_of(body)
    refunded_at = services.time_of(body, "refunded_at")
    with transaction.atomic():
        donation = Donation.objects.select_related("fund").filter(id=donation_id).first()
        if donation is None:
            raise ApiError(404, "捐赠不存在")
        existing = Refund.objects.select_related("donation").filter(external_ref=ref).first()
        if existing is not None:
            # D2：同引用不比较载荷
            return JsonResponse(services.refund_payload(existing, True), status=200)
        # D3：不校验「累计退款 ≤ 捐赠金额」
        refund = Refund.objects.create(
            external_ref=ref,
            donation=donation,
            amount_cents=amount,
            refunded_at=refunded_at,
        )
        LedgerEntry.objects.create(
            fund_id=donation.fund_id,
            kind="refund",
            amount_cents=-amount,
            ref=ref,
            occurred_at=refunded_at,
            period=local_period(refunded_at),
        )
    return JsonResponse(services.refund_payload(refund, False), status=201)


@_api
def grant_disbursements(request, grant_code):
    if request.method != "POST":
        return _method_not_allowed()
    body = _json_object(request)
    ref = services.ref_of(body, "external_ref")
    amount = services.amount_of(body)
    paid_at = services.time_of(body, "paid_at")
    with transaction.atomic():
        grant = Grant.objects.select_related("fund").filter(code=grant_code).first()
        if grant is None:
            raise ApiError(404, "拨款项目不存在")
        existing = Disbursement.objects.select_related("grant").filter(external_ref=ref).first()
        if existing is not None:
            # D2：同引用不比较载荷
            return JsonResponse(services.disbursement_payload(existing, True), status=200)
        if grant.status != "active":
            raise ApiError(422, "拨款已结项")
        # D4：不校验剩余额度（单笔与累计都不看）
        disbursement = Disbursement.objects.create(
            external_ref=ref,
            grant=grant,
            amount_cents=amount,
            paid_at=paid_at,
        )
        LedgerEntry.objects.create(
            fund_id=grant.fund_id,
            kind="disbursement",
            amount_cents=-amount,
            ref=ref,
            occurred_at=paid_at,
            period=local_period(paid_at),
        )
    return JsonResponse(services.disbursement_payload(disbursement, False), status=201)


@_api
def period_close(request, period):
    if request.method != "POST":
        return _method_not_allowed()
    if not isinstance(period, str) or not _PERIOD_RE.match(period):
        raise ApiError(422, "period 格式必须为 YYYY-MM")
    with transaction.atomic():
        existing = list(PeriodClose.objects.select_related("fund").filter(period=period))
        if existing:
            existing.sort(key=lambda pc: pc.fund.code)
            snaps = [
                {
                    "fund_code": pc.fund.code,
                    "closing_balance_cents": pc.closing_balance_cents,
                    "donation_cents": pc.donation_cents,
                    "refund_cents": pc.refund_cents,
                    "disbursement_cents": pc.disbursement_cents,
                }
                for pc in existing
            ]
            return JsonResponse({"period": period, "replayed": True, "snapshots": snaps}, status=200)
        funds = list(Fund.objects.all().order_by("code"))
        snaps = []
        for fund in funds:
            payload = services.fund_payload(fund)  # D8 口径 + D6 逐基金查库
            payload_closing = payload["donation_cents"] - payload["disbursement_cents"]
            # D5：期间发生额取全部历史，不按期间过滤；也不写入关账拦截
            PeriodClose.objects.create(
                period=period,
                fund=fund,
                closing_balance_cents=payload_closing,
                donation_cents=payload["donation_cents"],
                refund_cents=payload["refund_cents"],
                disbursement_cents=payload["disbursement_cents"],
            )
            snaps.append(
                {
                    "fund_code": fund.code,
                    "closing_balance_cents": payload_closing,
                    "donation_cents": payload["donation_cents"],
                    "refund_cents": payload["refund_cents"],
                    "disbursement_cents": payload["disbursement_cents"],
                }
            )
    return JsonResponse({"period": period, "replayed": False, "snapshots": snaps}, status=201)


def _date_param(request, name):
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return None
    if not _DATE_RE.match(raw):
        raise ApiError(422, "%s 必须为 YYYY-MM-DD" % name)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ApiError(422, "%s 必须为 YYYY-MM-DD" % name)


@_api
def ledger_csv(request):
    if request.method != "GET":
        return _method_not_allowed()
    fund_code = request.GET.get("fund_code")
    if fund_code == "":
        fund_code = None
    from_date = _date_param(request, "from")
    to_date = _date_param(request, "to")
    where = []
    params = []
    if fund_code is not None:
        where.append("f.code = %s")
        params.append(fund_code)
    if from_date is not None:
        start = local_day_start_utc(from_date)
        if start is not None:
            where.append("e.occurred_at >= %s")
            params.append(start)
    if to_date is not None:
        end = local_day_end_utc(to_date)
        where.append("e.occurred_at < %s")
        params.append(end)
    sql = (
        "SELECT f.code, e.occurred_at, e.kind, e.amount_cents, e.ref "
        "FROM ledger_ledgerentry e JOIN ledger_fund f ON f.id = e.fund_id"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY e.occurred_at ASC, e.id ASC"
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["基金编码", "发生日期", "类型", "金额(分)", "外部编号"])
    with connection.cursor() as cur:
        cur.execute(sql, params)
        for code, occurred_at, kind, amount_cents, ref in cur.fetchall():
            local_date = occurred_at.astimezone(CST).strftime("%Y-%m-%d")
            writer.writerow([code, local_date, _KIND_LABELS.get(kind, kind), amount_cents, ref])
    response = HttpResponse(buffer.getvalue().encode("utf-8"), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="ledger.csv"'
    return response
