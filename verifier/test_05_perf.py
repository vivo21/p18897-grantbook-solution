"""p 组（2 例）：查询条数预算（X-Grantbook-Queries）。

预算只看响应头里的真实 SQL 条数，不看耗时（耗时随机器波动，不可复现）。
"""
import harness as H


def _queries(resp):
    raw = resp.header("X-Grantbook-Queries")
    assert raw is not None, "响应缺少 X-Grantbook-Queries 头"
    assert raw.isdigit(), raw
    return int(raw)


def test_p1_fund_list_query_budget():
    r = H.get("/api/funds")
    assert r.status == 200, r
    assert len(r.json["items"]) == 5
    queries = _queries(r)
    assert queries <= 5, "GET /api/funds 执行了 %d 条 SQL（预算 ≤ 5）" % queries
    for item in r.json["items"]:
        assert set(item) == H.FUND_KEYS, item
    # 带筛选也保持预算内
    r = H.get("/api/funds?active=true")
    assert r.status == 200 and _queries(r) <= 5
    # 基金详情也应是常数条查询
    r = H.fund("F-GEN")
    assert r.status == 200 and _queries(r) <= 5
    assert r.json["balance_cents"] == H.db_balance("F-GEN")


def test_p2_donation_page_query_budget_and_refund_totals():
    # 自备 6 笔捐赠（F-GEN，2030-01，晚于其它用例的日期），保证两页各 5 条，不依赖其它用例写入的数据
    for i in range(1, 7):
        r = H.post(
            "/api/donations",
            {
                "external_ref": "p2-don-%d" % i,
                "fund_code": "F-GEN",
                "donor_name": "分页人",
                "amount_cents": 100 * i,
                "received_at": "2030-01-0%dT10:00:00+08:00" % i,
            },
        )
        assert r.status == 201, r
    r = H.get("/api/donations?fund_code=F-GEN&page=1&page_size=5")
    assert r.status == 200, r
    assert r.json["page_size"] == 5 and len(r.json["items"]) == 5
    assert r.json["total"] == H.scalar(
        "SELECT count(*) FROM ledger_donation d JOIN ledger_fund f ON f.id=d.fund_id WHERE f.code='F-GEN'"
    )
    assert [x["external_ref"] for x in r.json["items"]] == ["p2-don-6", "p2-don-5", "p2-don-4", "p2-don-3", "p2-don-2"]
    queries = _queries(r)
    assert queries <= 4, "GET /api/donations 一页 5 条执行了 %d 条 SQL（预算 ≤ 4）" % queries
    for row in r.json["items"]:
        assert set(row) == H.ROW_KEYS, row
        refunded = H.scalar(
            "SELECT COALESCE(SUM(amount_cents),0) FROM ledger_refund WHERE donation_id=%s", (row["id"],)
        )
        assert row["refunded_cents"] == refunded, row
        assert row["net_cents"] == row["amount_cents"] - refunded, row
    # 第二页也在预算内
    r = H.get("/api/donations?fund_code=F-GEN&page=2&page_size=5")
    assert r.status == 200 and len(r.json["items"]) == 5 and _queries(r) <= 4
