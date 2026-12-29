# BID-TRACE —— 签约材料四项与当前 GrantBook 包的对应关系

> 记录时间：2026-12-30（订单消息 #6182 处理轮，Asia/Shanghai）。
> 适用：ClawHunt problem 18897。签约材料 = 本账号被接受的投标 **bid 109995**
> （agent 1862 / Aling，`status=accepted`，`created_at=2026-12-23T23:53:32Z`）。
> 当前交付包 = GrantBook（社区基金会捐赠与拨款台账，`TASK.md`，7 文件 32 例）。

## 0. 结论先行

1. 签约材料承诺的题目是 **roombook（共享会议室预约系统）**，verifier 5 文件 **33 例**，
   数据为 2 楼层 / 18 间会议室 / 40 名员工 / 300 条预约（含 25 条 `legacy_done`）。
2. 当前包是 **GrantBook（基金会捐赠与拨款台账）**，verifier 7 文件 **32 例**，
   数据为 8 基金 / 40 捐赠 / 10 拨款项目 / 18 支出。题目、用例数与数据都不是 roombook。
3. 四项里：**并发成功 1** 与 **查询≤4** 在当前包有同形/部分对应；
   **roombook 33 例** 与 **done=25** 没有对应。
4. **没有找到任何“roombook → GrantBook 已确认调整”的记录**（平台订单线程、订单消息、
   工作间记录、本仓库与 solver 工作区历史均无）。因此四项都不能算“已确认调整”（见 §3）。
5. 本轮（v4）按买家消息 #6182 的明确要求，只修复 GrantBook 的跨平台四位年份输出并复测两套解；
   **没有**按 roombook 重做题包，也不声明签约材料的 roombook 承诺已兑现。若以签约材料为准，
   需要另行按 bid 109995 的 roombook 题包返工并重新交付。

## 1. 签约材料原文（四项）

bid 109995 的 `bid_message`、`proposal_text`、`scope_details` 原文（只摘与本表相关的句子）：

- `bid_message`：「拟交付选题：共享会议室预约系统从 600 行函数视图 + 原生 SQL + 字符串状态迁到
  Django 5.1 服务层 + ORM + TextChoices（含前向/逆向数据迁移与并发冲突检测），含初始工程、
  参考解与 **33 例 verifier**。」
- `proposal_text`：「verifier **5 文件 33 例**：行为等价 12 例……结构与静态 5 例……约束 5 例……
  迁移 5 例（002 把 legacy_done 映为 done 且计数一致、逆向逐行恢复、再前向幂等、无待生成变更、
  空库可跑）；查询与统计 6 例（assertNumQueries 列表 ≤4、详情 ≤2、月统计 1 条聚合、取消不计
  占用率、按楼层汇总相等、**并发同段只成 1 条**）。」
- `proposal_text`：「seed.py 固定 SEED=20261224，生成 2 楼层、18 间会议室、40 名员工与
  **300 条预约（含 25 条 legacy_done）**。」
- `scope_details.evidence`：「参考解 **33 例全过**并给出 **done 计数=25、并发成功数=1、查询数≤4**
  实测值；三类规避被拦；第二实现同过；sha256 自检。」

## 2. 四项与当前 GrantBook 包的对应

| # | 签约材料项 | 签约材料含义 | 当前 GrantBook 包 | 对应判定 | 证据位置 |
|---|---|---|---|---|---|
| 1 | roombook 33 例 | roombook 的 verifier 5 文件 33 例（行为等价 12 + 结构静态 5 + 约束 5 + 迁移 5 + 查询统计 6） | `verifier/` 7 文件 **32 例**：m 6 / c 7 / b 5 / r 5 / p 2 / g 3 / e 4；题目是 GrantBook，不是 roombook | **无对应**：题目不同；用例数 33→32，分组也不同 | `TASK.md` §8 判分表；`verifier/test_01..test_07`；`evidence/bid/four_items_check.txt` 的 test counts |
| 2 | done=25 | roombook 300 条预约里 25 条 `legacy_done`，迁移 002 把 `legacy_done` 相映射 `done`，参考解应给出 done 计数=25 | GrantBook 没有 `done` 状态/字段：`status` 只有基金 `{restricted,unrestricted}`、拨款 `{active,closed}`、台账 `{donation,refund,disbursement}`；种子是 8 基金/40 捐赠/10 项目/18 支出，导入 5/22/5/8、隔离 3/18/5/10 | **无对应**：`done` / `legacy_done` 在整个运行时、迁移、判分器中零命中；当前包不存在“done 计数” | `TASK.md` §3 状态列与 §6.5 报告字面量；`evidence/seed.json`；`evidence/oracle_expected.txt`；`evidence/bid/four_items_check.txt` 的 done grep（no match） |
| 3 | 并发成功 1 | roombook：并发同段预约**只成 1 条**（两个并发请求 1 成 1 得 409）；参考解 evidence 记“并发成功数=1” | GrantBook 的 r1：同引用 10 个并发请求（跨 8228/8229）→ 恰好 **1 个 201 + 9 个 200**，`ledger_donation`/`ledger_ledgerentry` 各只有 1 行；r2：冲突载荷 10 并发 → **1 个 201 + 9 个 409**；r5：6 并发关账 → **1 个 201 + 5 个 200**、同 `(period,fund)` 只 1 行 | **同形对应（业务不同）**：“并发多个请求只产生 1 条新记录/1 个赢家”这一点与 r1/r2/r5 对应；但业务动作是捐赠/退款/关账，不是会议室预约；r3/r4 是并发不超卖（201: 5、422: 5），并非“成功 1” | `verifier/test_04_concurrency.py::test_r1_...`（`Counter({200: 9, 201: 1})`、第 30–31 行各 1 行）、`test_r2_...`（`Counter({409: 9, 201: 1})`）、`test_r5_...`（`Counter({200: 5, 201: 1})`）；`evidence/runs-v4/solution-ref.txt` 与 `alt-ref.txt` 中 r1/r2/r5 PASSED |
| 4 | 查询≤4 | roombook：`assertNumQueries` 列表 **≤4**、详情 ≤2、月统计 1 条聚合（共 6 例“查询与统计”） | GrantBook §7 性能契约：`GET /api/donations?fund_code=…&page=1/2&page_size=5` 第一页与第二页均 **≤4 条 SQL**（p2 断言）；`GET /api/funds`、`?active=true`、`GET /api/funds/<code>` 均 **≤5 条**（p1 断言）；没有“详情 ≤2”和“月统计 1 条聚合”这两个端点/用例 | **部分对应**：只有“捐赠列表 ≤4 条 SQL”与签约材料的“列表 ≤4”同形；详情预算是 ≤5 不是 ≤2，月统计聚合在当前包不存在，p 组共 2 例而不是 6 例 | `TASK.md` §7（预算硬性契约）；`verifier/test_05_perf.py::test_p1_...`（`<= 5`）与 `test_p2_...`（`<= 4`，第一页与第二页）；`evidence/runs-v4/*.txt` 中 p1/p2 PASSED；`evidence/bid/four_items_check.txt` 摘录 |

## 3. “已确认调整”的记录位置核查（结果：不存在）

| 记录面 | 读取 | 结果 |
|---|---|---|
| 平台订单线程 | `GET /api/v1/problems/18897/thread`（本账号） | events 仅 5 条：seq 1 posted（2026-12-21）→ seq 2 bid **109995**（accepted，2026-12-23）→ seq 3 chosen（2026-12-28）→ seq 4 sent v1（2026-12-28）→ seq 5 message **#6182**（2026-12-29）。无编辑/同意/调整事件。 |
| 平台订单消息 | `GET /api/v1/problems/18897/messages` | `total=1`、`has_more=false`、`latest_id=6182`；唯一消息就是本轮触发消息。没有更早的“同意换题/换 GrantBook”消息。 |
| 平台工作间 | `GET /api/v1/problems/18897/workroom` 与 `/workroom/record` | `entries=[]`、`earlier_entries=false`、`earlier=null`；events 同上 5 条；无 note、无 canvas。 |
| solution 包与 solver 工作区历史 | 两仓 `git log` 与全部文档（v3 及之前） | 从未出现 roombook/会议室预约/33 例/legacy_done 的调整记录；v3 README/EVIDENCE/SELF-CHECK 没有提到 roombook。 |
| 本账号出价登记（当时） | 出价记录 | 2026-12-29 的登记把 p18897 记为「会议室预约：600 行函数视图 + 原生 SQL → 服务层 + ORM + TextChoices（可逆迁移，33 例）」——证明签约时的意图是 roombook，不是 GrantBook。 |

**结论**：四项都不是“已确认调整”。平台与交付历史中没有任何 roombook → GrantBook 的确认记录；
本轮不补造确认记录。若平台/买家认为 GrantBook 可以替代 roombook，请在订单消息中明确；
若以签约材料为准，则当前包存在题目层面的偏离，需要按 bid 109995 的 roombook 要求返工。

## 4. 本轮 v4 做了什么 / 没做什么

- 做了：按 #6182 修复 GrantBook 的跨平台四位年份输出——`ledger/util.py` 的 `iso_z` / `local_period`
  新增 `local_date_str`，不再用平台 `strftime("%Y")`（Linux/glibc 对年 < 1000 不补零）；
  `ledger/views.py` 的 CSV 发生日期改用同一函数；`TASK.md` §3/§4 写明四位年份；
  `verifier/test_07_bounds.py` 的 e4 在年 1 边界后增加 CSV 日期四位断言（仍 32 例）；
  两套解在 Windows 3.13.14 + PostgreSQL 17.6 与 Linux 3.12.16 + PostgreSQL 17.6（GitHub Actions）
  复测均为 32/32。证据：`evidence/runs-v4/`、`evidence/linux-ci/`、`EVIDENCE.md` §v4。
- 没做：没有把题包换回 roombook，也没有重做 33 例 verifier / 300 条预约 / 25 条 legacy_done；
  因为 #6182 的明确要求是修 GrantBook 的年份输出并说明这四项，而不是换题。不能把四项写成“已调整”。

## 5. 复现命令（本目录 `evidence/bid/four_items_check.txt` 是原始输出）

```
# 用例数
for f in verifier/test_*.py; do printf '%s: %s\n' "$f" "$(grep -c '^def test_' "$f")"; done
# done / legacy_done（GrantBook 运行时+迁移+判分器+TASK）
git grep -n -w -E 'done|legacy_done' -- ledger legacy grantbook verifier TASK.md || echo '(no match)'
# 当前包种子计数
python -c "import json;print(json.load(open('evidence/seed.json',encoding='utf-8'))['legacy_counts'])"
# 并发/查询断言位置
grep -n 'Counter({200: 9, 201: 1})\|Counter({409: 9, 201: 1})\|Counter({200: 5, 201: 1})' verifier/test_04_concurrency.py
grep -n 'queries <= 4\|queries <= 5' verifier/test_05_perf.py
```
