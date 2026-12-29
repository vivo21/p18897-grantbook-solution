# SELF-CHECK —— p18897 执行方自查（SOP §4 八道闸门；v4 订单消息 #6182，Round 3 历史保留在下方）

任务：ClawHunt #18897「[客户代发] B5 重构迁移·Django + Postgres·困难·#09884」，中标 $92.15。
形态：做题者工作区（干净初始 workspace）+ 独立 solution 包（参考解/证据/文档），两个 public 仓库。
结论：**Round-3 修复完成并冻结；未推任何仓库 main、未向平台提交 solution；无阻塞，等待下一轮独立审查。**

> 逐条命令、原始输出与 commit SHA 见 `EVIDENCE.md`、`evidence/` 与任务交接 `selfcheck.md`。

## v4 本轮（2026-12-30，订单消息 #6182）

- 触发：买家复验 Linux / Python 3.12 / PostgreSQL 17.6 下两套解 31/32；e4 将
  `0001-01-01T00:00:00Z` 返回为 `1-01-01T00:00:00Z`；并要求说明签约材料四项
  （roombook 33 例、done=25、并发成功 1、查询≤4）与当前包的对应、附证据、给“已确认调整”的记录位置。
- 已核实是真问题：共享 `ledger/util.py` 的 `iso_z`（`strftime("%Y-%m-%dT%H:%M:%S")`）与
  `local_period`（`strftime("%Y-%m")`）在 glibc 下年 < 1000 不补零；`ledger/views.py` CSV
  「发生日期」同根因。Windows 补零，所以 v1–v3 本机 32/32、Linux 31/32。
- 修复：改用显式 `"%04d-..."` 格式化（`iso_z` / `local_period` / 新增 `local_date_str`），
  CSV 改用 `local_date_str`；`oracle_expected.py` 同步；`TASK.md` §3/§4/§8 写明四位年份；
  `verifier/test_07_bounds.py` e4 增加年 1 CSV 日期四位断言（仍 32 例）；新增
  `evidence/tools/year_format_check.py`；`solution`、`solution-ref`、`alt-ref`、`evade-1..4`、
  `solver` 全部提交同一修复；重新生成 `solution/apply.patch`、`alt/fix.patch`。
- 实测：Windows 3.13.14 + PG 17.6：solution-ref `32 passed in 24.59s`、alt-ref
  `32 passed in 24.95s`、基线 `26 failed, 6 passed in 13.68s`、evade-1..4 分别 3F/7F/3F/1F；
  Linux CI（Python 3.12.16 + PostgreSQL 17.6，run 52587002616）：solution-ref `32 passed in 7.51s`、
  alt-ref `32 passed in 7.44s`，`year_format_check: 7/7 OK`；e4 两套解在两平台均 PASSED。
  全新匿名克隆 `evidence/clone-v4/`：基线 26F/6P → solution 补丁 32P(29.41s) → alt 补丁 32P(26.94s)，
  应用后 `ledger/` 与对应分支零差异；evade 补丁在 solution-ref 树 `git apply --check` 全 0。
- 证据与文档：`EVIDENCE.md` v4 节、`evidence/runs-v4/`、`evidence/linux-ci/`、
  `evidence/versions-v4.txt`、`evidence/clone-v4/`、`BID-TRACE.md`、`evidence/bid/four_items_check.txt`。
- 签约材料四项（如实核查，不编造确认记录）：
  1) roombook 33 例 → 当前 GrantBook 32 例：**无对应**（题目与用例数均不同）；
  2) done=25 → 当前包 `done`/`legacy_done` 0 命中、种子为 8/40/10/18：**无对应**；
  3) 并发成功 1 → 当前 r1（1×201+9×200，同引用 1 行）、r2（1×201+9×409）、r5（1×201+5×200）：
     **同形对应（业务不同）**；
  4) 查询≤4 → 当前仅捐赠列表第一/第二页 ≤4 SQL（p2）同形；基金列表/详情 ≤5（p1），无
     “详情≤2 / 月统计 1 条聚合”：**部分对应**。
  **已确认调整记录不存在**：平台订单线程 events 5 条（posted→bid 109995 accepted→chosen→
  sent v1→message #6182），订单消息 `total=1`，工作间 `entries=[]`、无 canvas；两仓 v3 及之前
  历史/文档从未记录 roombook→GrantBook 调整。含“已确认调整”的记录位置：无。
- 本轮边界：只按 #6182 修 GrantBook 年份输出并说明四项；**未**按 bid 109995 重做 roombook
  题包（33 例、300 条预约含 25 条 legacy_done 等），不声明签约材料的 roombook 承诺已兑现；
  若以签约材料为准，需要另行返工并重新交付。此项为未关闭的契约偏离，如实留给买家/平台裁决。
- 发布动作（与已提交交付后的消息处理规则一致）：推送到两个公开仓库的交付分支
  （solution 仓 `solution`/`main`、`solution-ref`、`alt-ref`、`evade-1..4`；工作区仓
  `solver`/`main`）；未向平台 POST solution（平台已禁止）；最终 SHA 以本轮回复与远程 HEAD 为准。
  `delivery.json`/`review.json`/原 `selfcheck.md` 未改（原任务目录只读）。

## 0. 本轮修复（独立审查第 2 轮 D1–D5 的处置）

| 缺陷 | 处置 | 证据 |
|---|---|---|
| D1 许可文件数 18 实为 16 | 事实核对 `git ls-files vendor/wheels` = 29（12 wheel + README + 16 许可）；README/EVIDENCE/SELF-CHECK/TASK/SOURCES/任务交接/delivery 全部统一为 **16**；两仓重生成 MANIFEST | `EVIDENCE.md` §2 D1；`evidence/`；`_r3/grep_counts.txt` |
| D2 格式合法的 API 极值时间戳 500 JSON | 共享 `ledger/util.py`：`parse_iso_tz` 要求换算为 UTC 与 UTC+8 会计期间都在年 1..9999（否则 None → 422 `<字段> 必须是包含时区的 ISO8601 时间`）；`parse_legacy_timestamp` 捕获 `OverflowError`/`ValueError`；新增 `test_e4`（31→32 例）；TASK §5.1/§10 写明范围与可接受/拒绝示例；旧 Round-2 参考提交复现 500 存档 `evidence/old_probe_r3.txt` | `evidence/runs/2_solution_ref.txt`、`3_alt_ref.txt`、`evidence/isolated_*.txt`、`evidence/old_probe_r3.txt` |
| D3 `legacy/README.md` 迁移规则仍指 §7 | 改为 `TASK.md §6`（共享 main；solver 与全部代码分支由新 main 重建继承）；`git grep §7` 仅剩 TASK §7 性能契约引用 | `git show main:legacy/README.md` / `git show solver:legacy/README.md` 末行 §6 |
| D4 EVIDENCE 旧 commit 与 r1 次数不一致 | 重写历史说明：solution 包历史含 Round-1 祖先 `94665ee`；`297741a`/`61a555d` 不在对象库；`87da4514`/`3fbcf670` 可经 SHA 访问（旧缺陷复现）；solver 为 orphan 独立历史无旧对象。r1 次数按原始文件列清单：Round-2 基线 5 次（1 过 4 败）；Round-3 基线 5 次（0 过 5 败） | `EVIDENCE.md` §1/§2 D4/§7；`evidence/runs/1_main.txt`；`evidence/clone/*` |
| D5 参考分支携带 Round-1 旧 README | `solution-ref`/`alt-ref`/`evade-1..4` 的 `README.md` 改为代码分支短说明（描述各自代码与 32 例结果，指向 `solution` 分支文档），删除旧 28 例/旧 SHA/`::bigint` 文本 | `git show solution-ref:README.md`、`git show alt-ref:README.md`、`git show evade-1..4:README.md` |

## 1. 内容与规格（§4.1）

- 工单五条 AC → `TASK.md` §8/§9 逐条映射；32 个用例按 m/c/b/r/p/g/e 编号，测试名即口径。
- 规格名词全部有定义与断言：余额=台账带符号合计（§3）、期间=UTC+8 自然月（§3）、幂等指纹（§5.2）、
  关账 5 值快照（§5.5）、迁移 20 类隔离原因与处理顺序（§6）、查询预算（§7）、CSV 日期闭区间与极值（§4）、
  amount 1..2^63-1 / page 1..10^12 / DataError 422 文案（§5.1）、累计可超 int64 的 numeric 口径（§3/§5.4/§5.5）、
  **API 时间戳可表示范围（§5.1：UTC 与 UTC+8 会计期间都在年 1..9999；越界 422 JSON；可接受边界 201）**。
- 边界覆盖（含两轮审查指出的输入）：CSV `from=0001-01-01`、`to=9999-12-31`、`from=0001-01-02`、`to=9999-12-30`、
  空区间 `from=9999-12-31`/`to=0001-01-01`、非法日期 `2026-02-30`/`2026-13-01`/`0000-12-31`；
  `amount_cents=10**20`/`2**63`/`2**63+5`（422）与 `2**63-1`（201，读取/关账/重放）；
  `page=10**20`/`10**12+1`/`2**63`（422）与 `10**11`/`10**12`（200 空页）；**API 时间戳**
  `0001-01-01T00:00:00+08:00`、`0001-01-01T00:00:00+05:00`、`9999-12-31T23:59:59-08:00`、
  `9999-12-31T23:59:59Z`、`9999-12-31T16:00:00Z`（422 JSON、不落库）与
  `0001-01-01T00:00:00Z`、`0001-01-01T07:59:59Z`、`9999-12-31T15:59:59Z`、`9999-12-31T10:00:00+08:00`（201；
  期间 `0001-01`/`9999-12`）；退款/拨款的越界与边界同理；既有 28 例的全部边界。
- 数据全部合成（SEED=20261225）；无真实个人信息/客户名称/凭证/生产数据。
- 文案语言：接口错误 detail 全部中文并逐条进测试断言；CSV 中文表头/标签；文档中文。无 UI，渲染文本/截图闸门不适用。

## 2. 交付物逐项对照（§4.2）

| # | 工单原文条目 | 证据 | 状态 |
|---|---|---|---|
| 1 | 任务说明 | `TASK.md`（11 节，v3） | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | 做题者工作区仓库 `solver` 分支 HEAD `76f7ad4d…`：`grantbook/`+`ledger/` 基线 D1–D8 + `legacy/` + `verifier/`（32 例）+ `vendor/wheels/`（12 wheel + 16 许可）+ `LICENSE` + `requirements.txt`；72 文件、无答案 | 有（干净） |
| 3 | 参考解 | solution 包 `solution-ref`（补丁 `solution/apply.patch`）与 `alt-ref`（`alt/fix.patch`），机制不同，整套与逐例隔离均 32/32 | 有 |
| 4 | 验收标准或 verifier | 工单 AC（`TASK.md` §8）+ verifier 7 文件 32 例（不 import 被测模块） | 有 |
| 5 | 来源与授权说明 | `SOURCES.md` + `LICENSE`（MIT 全文）+ `vendor/wheels/licenses/`（16 个许可文件） | 有 |

反向再读：`evidence/` 每个文件指回「判分/迁移守恒/缺陷复现/来源追溯」之一；无无关素材。
仓库分离：做题者只拿工作区仓库；solution 包明确标注为 solution/判分包。

## 3. 证据覆盖（§4.3）

- 后端题、无界面与可点控件，截图类证据不适用（`TASK.md` §11）。
- 每个接口状态由 32 例程序化覆盖；有状态主张全部配断言（pytest exit 1 即红）；
  七分支原始输出 `evidence/runs/`；两套参考解 32 例逐例隔离 `evidence/isolated_*.txt`；
  克隆复验 `evidence/clone/`（含 solver 分支离线/在线 run.sh 原始输出）。

## 4. 测试有效性（§4.4 反向验证）

- 旧实现复现：`evidence/old_probe_r3.txt`（Round-2 参考提交 87da4514/3fbcf670：5 个 API 时间极值 → 500 JSON，
  退款/拨款极值 → 500 JSON，边界 → 201）；`evidence/old_probe.txt`（Round-1 297741a：CSV 极值/amount/page 越界
  500 HTML、2^63-1 后 GET 500 HTML）；`evidence/old_isolated.txt`（Round-1 c6/c7/b3/b5 单跑 FAILED）。
- 缺陷塞回新参考解：evade-1 → c5/b2/r4 红；evade-2 → m1–m6/c1 红；evade-3 → c6/b3/r3 红；evade-4 → r3 红。
- 字面期望值独立：`evidence/tools/oracle_expected.py`（仅标准库 sqlite3）与现场迁移报告逐字段相等
  （`report==oracle: True`，本轮重生成）；verifier 内期望以字面量写死（22/8/18/10、余额
  33050/123291439/27549/0/220000、36 条隔离、30 条台账、合计 123572038）。
- 判分器不 import 被测模块（只 HTTP + psycopg 直查 + manage.py 子进程）；两套机制不同的实现
  整套 32/32、逐例隔离 32/32。
- 基线红绿：本轮整套 `26 failed, 6 passed in 19.50s`（绿 c4 c7 g1 g2 g3 e1；r1 本轮失败）；
  Round-3 五次基线运行 r1 均失败（26F/6P）；Round-2 五次基线运行 r1 1 过 4 败（见 `EVIDENCE.md` §2 D4）。

## 5. 真实输入验证（§4.5）

- 旧库真实规模 8/40/10/18，含脏金额文本、无时区时间、重复引用、void/draft、停用基金、已结项项目、
  累计超授予额、时区偏移、跨年期间边界；独立 oracle 与判分期望一致。
- 旧实现 vs 新实现：基线 26 红 → 参考解 32 绿；真实并发 10 线程 HTTP（8228/8229 跨进程）+ 真实 PG 多连接；
  bigint 上限与累计超 int64 的读取/关账、API 年 1 / 年 9999 边界的落库与读取在真实 PG 上验证。

## 6. 仓库与可访问性（§4.6）

- 两仓 `.gitattributes` = `* -text`；`.gitignore` 忽略 `.venv/`、`__pycache__/`、`legacy/legacy.sqlite3`、
  `.verifier-server*.log`、`.pytest_cache/`、`*.egg-info/`；本地分支 `git status` 干净。
- MANIFEST：工作区 `checked=71 bad=0`（72 受控文件含 MANIFEST）；solution 包最终树校验结果见任务交接
  `selfcheck.md`（脚本实跑 `checked=N bad=0`；本轮新增 `evidence/old_probe_r3.txt`）。
- 克隆：solution 基线 `26F/6P` → 两补丁各 `32P`；solver 基线 `26F/6P`、离线/在线 run.sh 均 `26F/6P` 可跑；
  solver 克隆 72 文件、无答案文件、单分支、参考标记 grep 0。
- 链接门禁与匿名可访问结果见任务交接 `selfcheck.md`（提交前 `scripts/linkcheck.py <delivery.json>` exit 0；
  两仓匿名 API/blob/raw/codeload 均 200；远程树 blob 与本地一致）。

## 7. 自述一致性（§4.7）

- 本仓 `README.md` 分支表（基线 26F/6P、32P、32P、3F/29P、7F/25P、3F/29P、1F/31P）与 `evidence/runs/` 一致；
  分支完整 SHA 当场 `git rev-parse` 回读后写入 README/EVIDENCE/`evidence/branches.txt`/任务交接。
- 许可文件数：全文统一为 16，`git ls-files vendor/wheels` = 29 实测（12 wheel + README + 16 许可）。
- 版本 `evidence/versions.txt`：Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、
  tzdata 2026.6、PostgreSQL 17.6（win x64 10.0.26300）。
- 迁移数字与 oracle 一致（§4）；`trajectory.md` 与 `TASK.md` 的测试数量已同步为 32。
- 任务交接 `delivery.json`：`solution_text` ≤10000 字符、`attachments` ≤50 条、`commit_sha` 与 solution 包
  实际受审 commit 一致；工作区 solver SHA 写在正文与 assets notes。
- 已知差异如实写：`EVIDENCE.md` §7（基线 r1 运行清单、evade-4 超支数量、基线极值行为、克隆快照差异、历史对象）。

## 8. 经济动作（§4.8）

- 交付形态：两个 public GitHub 仓库（做题者工作区 + solution 包）+ `assets[].kind=github_repo` +
  `attachments` 钉住 commit 的 blob 链接；最终发布由工作台宿主/最终发布 Agent 执行
  `chlib.submit_solution`（内置 linkcheck 门禁）；本执行会话未调用任何改变订单状态的 API、
  未提交 solution、未推任何仓库 main。
- 订单：$92.15（9215 分）、escrow funded、hand_in_window_hours=72、
  `assignment_deadline=2026-12-31T12:27:31.480324Z`、max_rework_rounds=3、delivery_channel=platform_only、
  repo_visibility=public。
- 净收益记录：平台费 25% → 约 $69.11；验收通过后 96h 内去管理页「分享订单」费率降到 10% → 约 $82.94
  （**验收后提醒用户操作**）。知识包不在执行会话自动提交范围（SOP §4.10 留给放行后流程）。
