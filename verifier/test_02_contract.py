"""c 组（7 例）：接口契约、字段校验、幂等冲突、退款/拨款边界与列表/CSV。"""
import csv
import io

import harness as H


def test_c1_fund_contract_and_errors():
    r = H.fund("F-GEN")
    assert r.status == 200, r
    assert set(r.json) == H.FUND_KEYS, r.json
    assert r.json["balance_cents"] == 123741439 - 450000
    assert r.json["donation_count"] == 8
    assert r.json["disbursement_cents"] == 450000
    assert r.json["refund_cents"] == 0

    r = H.get("/api/funds")
    assert r.status == 200 and set(r.json) == {"items", "total"} and r.json["total"] == 5
    assert [i["code"] for i in r.json["items"]] == ["F-EDU", "F-GEN", "F-HOPE", "F-OLD", "F-YOUTH"]
    for item in r.json["items"]:
        assert set(item) == H.FUND_KEYS, item

    r = H.get("/api/funds?active=true")
    assert r.status == 200 and [i["code"] for i in r.json["items"]] == ["F-EDU", "F-GEN", "F-HOPE", "F-YOUTH"]
    r = H.get("/api/funds?active=false")
    assert r.status == 200 and [i["code"] for i in r.json["items"]] == ["F-OLD"]
    r = H.get("/api/funds?active=maybe")
    assert r.status == 422 and r.json == {"detail": "active 必须是 true 或 false"}, r

    r = H.fund("F-NOPE")
    assert r.status == 404 and r.json == {"detail": "基金不存在"}, r
    r = H.post("/api/funds", {})
    assert r.status == 405 and r.json == {"detail": "方法不允许"}, r
    r = H.get("/api/nope")
    assert r.status == 404 and r.json == {"detail": "接口不存在"}, r
    r = H.get("/api/health")
    assert r.status == 200 and r.json == {"status": "ok", "database": "postgres"}, r
    r = H.api("DELETE", "/api/donations")
    assert r.status == 405 and r.json == {"detail": "方法不允许"}, r


def test_c2_donation_create_replay_and_conflict():
    before = H.fund("F-EDU").json
    body = {
        "external_ref": "c2-ref-1",
        "fund_code": "F-EDU",
        "donor_name": "测试捐赠人",
        "amount_cents": 12345,
        "received_at": "2026-05-10T09:30:00+08:00",
    }
    r = H.post("/api/donations", body)
    assert r.status == 201, r
    assert set(r.json) == H.DONATION_KEYS, r.json
    assert r.json["replayed"] is False
    assert r.json["external_ref"] == "c2-ref-1"
    assert r.json["fund_code"] == "F-EDU"
    assert r.json["donor_name"] == "测试捐赠人"
    assert r.json["amount_cents"] == 12345
    assert r.json["received_at"] == "2026-05-10T01:30:00Z"
    assert r.json["refunded_cents"] == 0 and r.json["net_cents"] == 12345
    first_id = r.json["id"]

    after = H.fund("F-EDU").json
    assert after["balance_cents"] == before["balance_cents"] + 12345
    assert after["donation_cents"] == before["donation_cents"] + 12345
    assert after["donation_count"] == before["donation_count"] + 1
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref='c2-ref-1'") == 1
    assert H.fetchone(
        "SELECT kind, amount_cents, period FROM ledger_ledgerentry WHERE ref='c2-ref-1'"
    ) == ("donation", 12345, "2026-05")

    # 同引用、同载荷（换成等价的 UTC 写法）→ 幂等重放
    replay = dict(body)
    replay["received_at"] = "2026-05-10T01:30:00Z"
    r = H.post("/api/donations", replay)
    assert r.status == 200, r
    assert r.json["replayed"] is True and r.json["id"] == first_id
    assert H.fund("F-EDU").json["balance_cents"] == after["balance_cents"]

    # 同引用、不同金额 / 不同时间 → 409，且不新增记录
    conflict = dict(body)
    conflict["amount_cents"] = 999
    r = H.post("/api/donations", conflict)
    assert r.status == 409 and r.json == {"detail": "幂等键已被不同请求使用"}, r
    conflict = dict(body)
    conflict["received_at"] = "2026-05-10T01:30:01Z"
    r = H.post("/api/donations", conflict)
    assert r.status == 409, r
    conflict = dict(body)
    conflict["fund_code"] = "F-HOPE"
    r = H.post("/api/donations", conflict)
    assert r.status == 409, r
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref='c2-ref-1'") == 1


def test_c3_donation_field_validation():
    base = {
        "external_ref": "c3-ref",
        "fund_code": "F-GEN",
        "donor_name": "校验人",
        "amount_cents": 100,
        "received_at": "2026-05-10T10:00:00+08:00",
    }
    for missing in ("external_ref", "fund_code", "donor_name", "amount_cents", "received_at"):
        body = dict(base)
        body.pop(missing)
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "字段 %s 必填" % missing}, (missing, r)
    r = H.post("/api/donations", {})
    assert r.status == 422 and r.json == {"detail": "字段 external_ref 必填"}, r

    for bad in (0, -5, "100", True, False, 100.5, None, [100]):
        body = dict(base)
        body["amount_cents"] = bad
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, (bad, r)

    for bad in ("", "   ", "X" * 65, 123):
        body = dict(base)
        body["external_ref"] = bad
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "external_ref 必须为非空字符串，最长 64 个字符"}, (bad, r)

    for bad in ("", "   ", "人" * 101, 123):
        body = dict(base)
        body["donor_name"] = bad
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "donor_name 必须为非空字符串，最长 100 个字符"}, (bad, r)

    for bad in ("2026-05-10T10:00:00", "2026-05-10", "not-a-date", "", 12345):
        body = dict(base)
        body["received_at"] = bad
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "received_at 必须是包含时区的 ISO8601 时间"}, (bad, r)

    for bad_fund in ("", "F-NOPE"):
        body = dict(base)
        body["fund_code"] = bad_fund
        r = H.post("/api/donations", body)
        assert r.status == 422, (bad_fund, r)
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref='c3-ref'") == 0

    r = H.raw_post("/api/donations", "{not-json")
    assert r.status == 400 and r.json == {"detail": "请求体不是有效的 JSON"}, r
    r = H.raw_post("/api/donations", "")
    assert r.status == 400 and r.json == {"detail": "请求体不是有效的 JSON"}, r
    r = H.raw_post("/api/donations", "[1, 2]")
    assert r.status == 400 and r.json == {"detail": "请求体必须是 JSON 对象"}, r


def test_c4_unknown_or_inactive_fund_rejected():
    body = {
        "external_ref": "c4-ref-1",
        "fund_code": "F-NOPE",
        "donor_name": "校验人",
        "amount_cents": 100,
        "received_at": "2026-05-10T10:00:00+08:00",
    }
    r = H.post("/api/donations", body)
    assert r.status == 422 and r.json == {"detail": "基金不存在"}, r
    body["external_ref"] = "c4-ref-2"
    body["fund_code"] = "F-OLD"
    r = H.post("/api/donations", body)
    assert r.status == 422 and r.json == {"detail": "基金已停用"}, r
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref LIKE 'c4-ref-%'") == 0
    # 校验顺序：格式校验先于基金存在性
    body["external_ref"] = "c4-ref-3"
    body["amount_cents"] = 0
    r = H.post("/api/donations", body)
    assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, r


def test_c5_refund_lifecycle_and_caps():
    before = H.fund("F-GEN").json["balance_cents"]
    r = H.post(
        "/api/donations",
        {
            "external_ref": "c5-don",
            "fund_code": "F-GEN",
            "donor_name": "退款人",
            "amount_cents": 10000,
            "received_at": "2026-05-10T12:00:00+08:00",
        },
    )
    assert r.status == 201, r
    donation_id = r.json["id"]

    refund = {
        "external_ref": "c5-r1",
        "amount_cents": 3000,
        "refunded_at": "2026-05-11T10:00:00+08:00",
    }
    r = H.post("/api/donations/%d/refund" % donation_id, refund)
    assert r.status == 201, r
    assert set(r.json) == H.REFUND_KEYS, r.json
    assert r.json["donation_id"] == donation_id and r.json["external_ref"] == "c5-r1"
    assert r.json["amount_cents"] == 3000 and r.json["refunded_at"] == "2026-05-11T02:00:00Z"
    assert r.json["replayed"] is False
    assert r.json["refunded_total_cents"] == 3000 and r.json["net_cents"] == 7000

    r = H.post(
        "/api/donations/%d/refund" % donation_id,
        {"external_ref": "c5-r2", "amount_cents": 8000, "refunded_at": "2026-05-11T10:05:00+08:00"},
    )
    assert r.status == 422 and r.json == {"detail": "退款金额超过可退余额"}, r
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE external_ref='c5-r2'") == 0

    r = H.post(
        "/api/donations/%d/refund" % donation_id,
        {"external_ref": "c5-r2", "amount_cents": 7000, "refunded_at": "2026-05-11T10:05:00+08:00"},
    )
    assert r.status == 201, r
    assert r.json["refunded_total_cents"] == 10000 and r.json["net_cents"] == 0

    r = H.post(
        "/api/donations/%d/refund" % donation_id,
        {"external_ref": "c5-r3", "amount_cents": 1, "refunded_at": "2026-05-11T10:06:00+08:00"},
    )
    assert r.status == 422 and r.json == {"detail": "退款金额超过可退余额"}, r

    # 重放第一笔：返回当前累计与净额，replayed=true，不再入账
    r = H.post("/api/donations/%d/refund" % donation_id, refund)
    assert r.status == 200, r
    assert r.json["replayed"] is True and r.json["refunded_total_cents"] == 10000
    assert r.json["net_cents"] == 0

    # 同引用不同载荷 → 409
    conflict = dict(refund)
    conflict["amount_cents"] = 3001
    r = H.post("/api/donations/%d/refund" % donation_id, conflict)
    assert r.status == 409 and r.json == {"detail": "幂等键已被不同请求使用"}, r

    r = H.post("/api/donations/999999999/refund", refund)
    assert r.status == 404 and r.json == {"detail": "捐赠不存在"}, r

    r = H.post("/api/donations/%d/refund" % donation_id, {"external_ref": "c5-r4", "amount_cents": 0, "refunded_at": "2026-05-11T10:00:00Z"})
    assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, r
    r = H.post("/api/donations/%d/refund" % donation_id, {"external_ref": "c5-r4", "refunded_at": "2026-05-11T10:00:00Z"})
    assert r.status == 422 and r.json == {"detail": "字段 amount_cents 必填"}, r
    r = H.post("/api/donations/%d/refund" % donation_id, {"external_ref": "c5-r4", "amount_cents": 1, "refunded_at": "2026-05-11T10:00:00"})
    assert r.status == 422 and r.json == {"detail": "refunded_at 必须是包含时区的 ISO8601 时间"}, r

    # 基金余额按台账净额变化：+10000 −3000 −7000 = 0（相对增量，不依赖其它用例）
    assert H.fund("F-GEN").json["balance_cents"] == before
    assert H.db_balance("F-GEN") == before
    got = H.get("/api/donations?fund_code=F-GEN&page=1&page_size=100")
    row = [x for x in got.json["items"] if x["external_ref"] == "c5-don"][0]
    assert row["refunded_cents"] == 10000 and row["net_cents"] == 0


def test_c6_disbursement_caps_and_replay():
    # 自建专用拨款项目（只新增 ledger_grant 行，不新增基金）：额度 100000，挂在 F-EDU
    H.make_grant("G-C6", "F-EDU", 100000)
    before = H.fund("F-EDU").json["balance_cents"]
    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-1", "amount_cents": 1000, "paid_at": "2026-05-12T00:00:00Z"},
    )
    assert r.status == 201, r
    assert set(r.json) == H.DISBURSEMENT_KEYS, r.json
    assert r.json["grant_code"] == "G-C6" and r.json["amount_cents"] == 1000
    assert r.json["paid_at"] == "2026-05-12T00:00:00Z"
    assert r.json["replayed"] is False and r.json["remaining_cents"] == 99000

    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-2", "amount_cents": 200000, "paid_at": "2026-05-12T00:01:00Z"},
    )
    assert r.status == 422 and r.json == {"detail": "拨款金额超过可用额度"}, r

    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-2", "amount_cents": 99000, "paid_at": "2026-05-12T00:01:00Z"},
    )
    assert r.status == 201, r
    assert r.json["remaining_cents"] == 0

    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-3", "amount_cents": 1, "paid_at": "2026-05-12T00:02:00Z"},
    )
    assert r.status == 422 and r.json == {"detail": "拨款金额超过可用额度"}, r

    r = H.post(
        "/api/grants/G-DONE/disbursements",
        {"external_ref": "c6-disb-4", "amount_cents": 1, "paid_at": "2026-05-12T00:03:00Z"},
    )
    assert r.status == 422 and r.json == {"detail": "拨款已结项"}, r

    r = H.post(
        "/api/grants/G-NOPE/disbursements",
        {"external_ref": "c6-disb-5", "amount_cents": 1, "paid_at": "2026-05-12T00:03:00Z"},
    )
    assert r.status == 404 and r.json == {"detail": "拨款项目不存在"}, r

    # 重放第一笔：replayed=true，remaining 为当前剩余
    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-1", "amount_cents": 1000, "paid_at": "2026-05-12T00:00:00Z"},
    )
    assert r.status == 200 and r.json["replayed"] is True and r.json["remaining_cents"] == 0, r

    r = H.post(
        "/api/grants/G-C6/disbursements",
        {"external_ref": "c6-disb-1", "amount_cents": 1001, "paid_at": "2026-05-12T00:00:00Z"},
    )
    assert r.status == 409 and r.json == {"detail": "幂等键已被不同请求使用"}, r

    r = H.post(
        "/api/grants/G-OPEN/disbursements",
        {"external_ref": "c6-disb-6", "amount_cents": 1, "paid_at": "2026-05-12T00:00:00"},
    )
    assert r.status == 422 and r.json == {"detail": "paid_at 必须是包含时区的 ISO8601 时间"}, r
    r = H.post(
        "/api/grants/G-OPEN/disbursements",
        {"external_ref": "c6-disb-6", "amount_cents": 1},
    )
    assert r.status == 422 and r.json == {"detail": "字段 paid_at 必填"}, r

    assert H.scalar(
        "SELECT COALESCE(SUM(amount_cents),0) FROM ledger_disbursement x JOIN ledger_grant g ON g.id=x.grant_id WHERE g.code='G-C6'"
    ) == 100000
    assert H.fund("F-EDU").json["balance_cents"] == before - 100000
    assert H.db_balance("F-EDU") == before - 100000


def test_c7_list_pagination_and_csv():
    for i, (day, amount) in enumerate(((1, 100), (2, 200), (3, 300)), start=1):
        r = H.post(
            "/api/donations",
            {
                "external_ref": "c7-%d" % i,
                "fund_code": "F-YOUTH",
                "donor_name": "列表人",
                "amount_cents": amount,
                "received_at": "2026-06-0%dT10:00:00+08:00" % day,
            },
        )
        assert r.status == 201, r

    total_youth = H.scalar(
        "SELECT count(*) FROM ledger_donation d JOIN ledger_fund f ON f.id=d.fund_id WHERE f.code='F-YOUTH'"
    )
    r = H.get("/api/donations?fund_code=F-YOUTH&page=1&page_size=2")
    assert r.status == 200, r
    assert set(r.json) == {"items", "total", "page", "page_size"}
    assert r.json["total"] == total_youth and r.json["page"] == 1 and r.json["page_size"] == 2
    assert [x["external_ref"] for x in r.json["items"]] == ["c7-3", "c7-2"]
    for row in r.json["items"]:
        assert set(row) == H.ROW_KEYS, row
        assert row["refunded_cents"] == 0 and row["net_cents"] == row["amount_cents"]
        assert row["received_at"].endswith("Z")

    r = H.get("/api/donations?fund_code=F-YOUTH&page=2&page_size=2")
    assert [x["external_ref"] for x in r.json["items"]] == ["c7-1", "D-033"], r.json
    r = H.get("/api/donations?fund_code=F-YOUTH&page=3&page_size=2")
    assert [x["external_ref"] for x in r.json["items"]] == ["D-004"], r.json
    r = H.get("/api/donations?fund_code=F-YOUTH&page=4&page_size=2")
    assert r.json["items"] == [] and r.json["total"] == total_youth
    r = H.get("/api/donations?fund_code=F-NOPE")
    assert r.json == {"items": [], "total": 0, "page": 1, "page_size": 20}

    for query, detail in (
        ("page=0", "page 必须为正整数"),
        ("page=abc", "page 必须为正整数"),
        ("page=-1", "page 必须为正整数"),
        ("page_size=0", "page_size 必须在 1 到 100 之间"),
        ("page_size=101", "page_size 必须在 1 到 100 之间"),
        ("page_size=abc", "page_size 必须在 1 到 100 之间"),
    ):
        r = H.get("/api/donations?" + query)
        assert r.status == 422 and r.json == {"detail": detail}, (query, r)

    r = H.get("/api/reports/ledger.csv?fund_code=F-YOUTH&from=2026-06-01&to=2026-06-03")
    assert r.status == 200, r
    assert r.header("Content-Type").startswith("text/csv"), r.header("Content-Type")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows == [
        ["基金编码", "发生日期", "类型", "金额(分)", "外部编号"],
        ["F-YOUTH", "2026-06-01", "捐赠", "100", "c7-1"],
        ["F-YOUTH", "2026-06-02", "捐赠", "200", "c7-2"],
        ["F-YOUTH", "2026-06-03", "捐赠", "300", "c7-3"],
    ], rows

    # 自备一组「捐赠 + 两笔退款」验证 CSV 的类型中文标签与负值（F-EDU，2026-09，只有本用例的数据）
    r = H.post(
        "/api/donations",
        {
            "external_ref": "c7-don",
            "fund_code": "F-EDU",
            "donor_name": "列表人",
            "amount_cents": 10000,
            "received_at": "2026-09-10T10:00:00+08:00",
        },
    )
    assert r.status == 201, r
    c7_donation_id = r.json["id"]
    r = H.post(
        "/api/donations/%d/refund" % c7_donation_id,
        {"external_ref": "c7-r1", "amount_cents": 3000, "refunded_at": "2026-09-11T10:00:00+08:00"},
    )
    assert r.status == 201, r
    r = H.post(
        "/api/donations/%d/refund" % c7_donation_id,
        {"external_ref": "c7-r2", "amount_cents": 7000, "refunded_at": "2026-09-11T10:05:00+08:00"},
    )
    assert r.status == 201, r
    r = H.get("/api/reports/ledger.csv?fund_code=F-EDU&from=2026-09-01&to=2026-09-30")
    rows = list(csv.reader(io.StringIO(r.text)))[1:]
    assert rows == [
        ["F-EDU", "2026-09-10", "捐赠", "10000", "c7-don"],
        ["F-EDU", "2026-09-11", "退款", "-3000", "c7-r1"],
        ["F-EDU", "2026-09-11", "退款", "-7000", "c7-r2"],
    ], rows

    for query, detail in (
        ("from=2026/06/01", "from 必须为 YYYY-MM-DD"),
        ("to=2026-13-01", "to 必须为 YYYY-MM-DD"),
    ):
        r = H.get("/api/reports/ledger.csv?" + query)
        assert r.status == 422 and r.json == {"detail": detail}, (query, r)
