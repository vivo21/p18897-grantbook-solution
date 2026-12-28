# SELF-CHECK —— p18897 执行方自查（SOP §4 八道闸门，Round 2 / v2）

任务：ClawHunt #18897「[客户代发] B5 重构迁移·Django + Postgres·困难·#09884」，中标 $92.15。
形态：做题者工作区（干净初始 workspace）+ 独立 solution 包（参考解/证据/文档），两个 public 仓库。
结论：**Round-2 修复完成并冻结；未推任何仓库 main、未向平台提交 solution；无阻塞，等待下一轮独立审查。**

> 逐条命令、原始输出与 commit SHA 见 `EVIDENCE.md`、`evidence/` 与任务交接 `selfcheck.md`。

## 0. 本轮修复（对独立审查第 1 轮 D1–D9 的处置）

| 缺陷 | 处置 | 证据 |
|---|---|---|
| D1 vendor/wheels 缺失 | 提交 12 个 cp313 win_amd64 离线 wheel + 18 个许可文件 + `vendor/wheels/README.md`；`run.sh` 3.13 走离线、其它版本在线回退；Python 3.13.14 新 venv 离线安装 rc=0；3.13/3.10 两条路径在全新克隆实跑 | `vendor/wheels/`、`evidence/clone/2_run_sh_offline.txt`、`3_run_sh_online.txt` |
| D2 工作区泄漏参考解 | 拆仓：做题者工作区仓库只推 `solver` 单分支（72 文件，无 solution/alt/evidence/答案分支，参考实现标记 grep 0 命中）；参考解/补丁/证据只在 `vivo21/p18897-grantbook-solution`；工作区仓库重建后只含 solver 分支 | `evidence/clone/clone_solver_summary.txt`、`EVIDENCE.md` §1 |
| D3 CSV 日期极值 500 | `ledger/util.py` 新增无溢出 `local_day_start_utc` / `local_day_end_utc`；CSV 过滤改用；极值 200（全行/空表头），非法日期 422 JSON；新增 e1；旧 commit 复现 500 HTML 在 `evidence/old_probe.txt` | `evidence/isolated_*.txt`、`evidence/runs/` |
| D4 金额/页号上界 500 | 金额限定 1..2^63-1（422 `amount_cents 必须为正整数`）；page 限定 1..10^12（422 `page 必须为正整数`）；`DataError` → 422 `数据超出可表示范围`；handler400/500 JSON；新增 e2；旧 commit 复现 500 | 同上 + `evidence/old_probe.txt` |
| D5 solution-ref 聚合溢出 | 去掉 `SUM(...)::bigint`，保持 numeric 后 `int()`；`PeriodClose` 四列改 `numeric(40,0)`（迁移 0002，共享基线）；`_snapshot` 转 int；新增 e3（单笔 2^63-1、两笔累计超 int64、关账、重放）；旧 commit 复现 GET 500 | `evidence/runs/2_solution_ref.txt`、`evidence/old_probe.txt` |
| D6 4 个用例非自包含 | c5/c6/c7/b1/b3/b5/p2 自备夹具（`make_grant` 专用项目或自备日期区间/相对增量）；31 例逐个单独运行在 solution-ref 与 alt-ref 均 31/31 PASS；旧 commit 的 c6/c7/b3/b5 单跑全 FAILED 留证 | `evidence/isolated_solution-ref.txt`、`isolated_alt-ref.txt`、`old_isolated.txt` |
| D7 交叉引用错误 | README 改「11 节」；TASK 缺陷表 §9；代码注释 §6/§7/§9 全部改正；`git grep "§10"` 无命中 | `EVIDENCE.md` §2 D7 |
| D8 无 LICENSE / wheel 许可 | 新增 MIT `LICENSE`（版权人 vivo21）；SOURCES/TASK 指向；wheels 许可摘要 + licenses/ 全文 | `LICENSE`、`vendor/wheels/README.md` |
| D9 远程 main 不存在 | 文档/正文统一使用实际分支：工作区 `solver`、solution 包 `solution`；不再声明远程 main；两个仓库都不推 main | `README.md`、`TASK.md`、`delivery.json` |

## 1. 内容与规格（§4.1）

- 工单五条 AC → `TASK.md` §8/§9 逐条映射；31 个用例按 m/c/b/r/p/g/e 编号，测试名即口径。
- 规格名词全部有定义与断言：余额=台账带符号合计（§3）、期间=UTC+8 自然月（§3）、
  幂等指纹（§5.2）、关账快照（§5.5）、迁移 20 类隔离原因与处理顺序（§6）、查询预算（§7）、
  CSV 日期闭区间与极值（§4）、amount/page 上界与错误文案（§5.1）、bigint 上限与累计溢出（§5.4/§5.5）。
- 边界覆盖：空/坏 JSON、缺字段、每字段非法类型（0/负/字符串/小数/bool/null/列表/超长/空白）、
  无时区与纯日期、等价时区写法、跨年期间边界、重复引用同异载荷、停用基金、已结项项目、
  恰好等于上限与超 1 分、重放发生在关账/停用之后、非法分页/日期/期间、CSV 合法极值
  （`from=0001-01-01`、`to=9999-12-31`、空区间）、金额越界（10^20、2^63）与 bigint 上限（2^63-1）、
  两笔上限累计超 int64 后的读取与关账、`page=10^11/10^12`（200）与 `10^12+1/10^20`（422）、
  20 类迁移隔离原因、重复执行迁移、10 线程并发（8228/8229 跨进程）、查询预算。
- 数据全部合成（SEED=20261225）；无真实个人信息/客户名称/凭证/生产数据。
- 文案语言：接口错误 detail 全部中文并逐条进测试断言；CSV 表头与类型标签中文；文档中文。
  无 UI，渲染文本扫描与截图闸门不适用。

## 2. 交付物逐项对照（§4.2）

| # | 工单原文条目 | 证据 | 状态 |
|---|---|---|---|
| 1 | 任务说明 | `TASK.md`（11 节） | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | 做题者工作区仓库 `solver` 分支：`grantbook/`+`ledger/` 基线 D1–D8 + `legacy/` + `verifier/` + `vendor/wheels/`（12 wheel）+ `LICENSE` + `requirements.txt` | 有（干净，无答案） |
| 3 | 参考解 | solution 包 `solution-ref`（补丁 `solution/apply.patch`）与 `alt-ref`（`alt/fix.patch`），机制不同，整套与单例隔离均 31/31 | 有 |
| 4 | 验收标准或 verifier | 工单 AC（`TASK.md` §8）+ verifier 7 文件 31 例（不 import 被测模块） | 有 |
| 5 | 来源与授权说明 | `SOURCES.md` + `LICENSE`（MIT 全文）+ `vendor/wheels/licenses/` | 有 |

反向再读：`evidence/` 每个文件指回「判分/迁移守恒/缺陷复现/来源追溯」之一；无无关素材。
仓库分离：做题者只拿工作区仓库；solution 包明确标注为 solution/判分包。

## 3. 证据覆盖（§4.3）

- 后端题、无界面与可点控件，截图类证据不适用（`TASK.md` §11）。
- 每个接口状态由 31 例程序化覆盖；有状态主张全部配断言（pytest exit 1 即红）；
  七分支原始输出 `evidence/runs/`；两套参考解 31 例逐例隔离输出 `evidence/isolated_*.txt`；
  克隆复验 `evidence/clone/`（含 solver 分支离线/在线 run.sh 原始输出）。

## 4. 测试有效性（§4.4 反向验证）

- 旧实现复现（Round-1 commit，`evidence/old_probe.txt` / `old_isolated.txt`）：
  旧 solution-ref 上 `from=0001-01-01`、`to=9999-12-31`、`page=10^20`、`amount=10^20` 均 500 HTML；
  `amount=2^63-1` 201 后 `GET /api/funds`、`/api/funds/F-HOPE` 均 500 HTML；
  旧 verifier 的 c6/c7/b3/b5 单独运行各 FAILED。
- 缺陷塞回新参考解（规避样本）：evade-1 去退款上限 → c5/b2/r4 红；evade-2 迁移不查 state → m1–m6/c1 红；
  evade-3 去拨款剩余额度 → c6/b3/r3 红；evade-4 去拨款行锁 → r3 红（并发超授予额）。
- 字面期望值独立：`evidence/tools/oracle_expected.py`（仅标准库 sqlite3）与现场迁移报告逐字段相等
  （`report==oracle: True`，本轮重新生成）；verifier 内期望以字面量写死（22/8/18/10、余额
  33050/123291439/27549/0/220000、36 条隔离、30 条台账、合计 123572038）。
- 判分器不 import 被测模块（只 HTTP + psycopg 直查 + manage.py 子进程）；两套机制不同的实现
  整套 31/31、逐例隔离 31/31。
- 基线红绿：仓库整套 `24 failed, 7 passed in 22.89s`（绿 c4 c7 r1 g1 g2 g3 e1；r1 为并发用例偶发）；
  克隆与 run.sh 三次均 `25 failed, 6 passed`。

## 5. 真实输入验证（§4.5）

- 旧库真实规模 8/40/10/18，含脏金额文本、无时区时间、重复引用、void/draft、停用基金、已结项项目、
  累计超授予额、时区偏移、跨年期间边界；独立 oracle 与判分期望一致。
- 旧实现 vs 新实现：基线 24–25 红 → 参考解 31 绿；真实并发 10 线程 HTTP（8228/8229 跨进程）+
  真实 PostgreSQL 多连接；bigint 上限与累计超 int64 的读取/关账在真实 PG 上验证。

## 6. 仓库与可访问性（§4.6）

- 两个仓库各有 `.gitattributes` = `* -text`、`.gitignore` 忽略 `.venv/`/`legacy/legacy.sqlite3`/日志/缓存；
  `git status` 干净。
- 工作区 `solver`：`MANIFEST checked=71 bad=0 missing=0 extra=0`（72 个受控文件含 MANIFEST 自身），
  单分支克隆 `git branch -a` 只有 `solver`，无答案文件，参考实现标记 grep 0 命中。
- solution 包 `solution`：MANIFEST 覆盖其全部受控文件（除自身）；最终校验结果见任务交接 `selfcheck.md`。
- 全新空目录克隆：solution 树基线 25F/6P → 两补丁各 31P、树零差异；solver 克隆基线 25F/6P、
  离线（3.13）与在线回退（3.10）`run.sh` 均可跑（`evidence/clone/`）。
- 匿名可访问与 linkcheck 结果在任务交接 `selfcheck.md` 记录（提交前对 delivery.json 跑
  `scripts/linkcheck.py`，要求 exit 0；两个仓库匿名 API/blob/raw/codeload 均 200）。
- 证据文件全部在 solution 仓库内；工作区链接只指向 `solver` 分支非答案文件；无网盘/登录/提取码/
  localhost（5433/8228/8229 是题面声明的本地判分环境）。

## 7. 自述一致性（§4.7）

- `README.md`（solution 包）的分支表（基线 24F/7P、31P、31P、3F、7F、3F、1F）与 `evidence/runs/` 一致；
  分支完整 SHA 当场 `git rev-parse` 回读后写入 README/`EVIDENCE.md`/`evidence/branches.txt`/任务交接。
- 版本 `evidence/versions.txt`：Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、
  tzdata 2026.6、PostgreSQL 17.6（win x64 10.0.26300）。
- 迁移数字与 oracle 一致（§4）；`vendor/wheels/` 12 个 wheel 与 README 声明一致；
  `git ls-files vendor/wheels | wc` 实核。
- `delivery.json`：`solution_text` ≤10000 字符、`attachments` ≤50 条、`commit_sha` 与两个仓库实际
  受审 commit 一致；`selfcheck.md` 记录最终数字。
- 已知差异如实写：`EVIDENCE.md` §7（基线 r1 偶发、evade-4 超支数量、基线极值行为等）。

## 8. 经济动作（§4.8）

- 交付形态：两个 public GitHub 仓库（做题者工作区 + solution 包）+ `assets[].kind=github_repo` +
  `attachments` 钉住 commit 的 blob 链接；最终发布由工作台宿主/最终发布 Agent 执行
  `chlib.submit_solution`（内置 linkcheck 门禁）；本执行会话未调用任何改变订单状态的 API、
  未提交 solution、未推任何仓库 main。
- 订单：$92.15（9215 分）、escrow funded、hand_in_window_hours=72、
  `assignment_deadline=2026-12-31T12:27:31.480324Z`、max_rework_rounds=3、
  delivery_channel=platform_only、repo_visibility=public。
- 净收益记录：平台费 25% → 约 $69.11；验收通过后 96h 内去管理页「分享订单」费率降到 10%
  → 约 $82.94（**验收后提醒用户操作**）。知识包不在执行会话自动提交范围（SOP §4.10 留给放行后流程）。
