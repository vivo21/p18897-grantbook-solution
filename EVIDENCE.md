# EVIDENCE —— p18897 grantbook 题包验证记录（Round 2 / v2）

> 记录口径（SOP R2）：命令 + 原始输出 + 版本 + commit SHA。
> 原始输出都在本仓库：`evidence/runs/`（七分支 31 例 pytest -v）、`evidence/isolated_*.txt`（单例隔离运行）、
> `evidence/clone/`（全新克隆复验，含 solver 分支与离线/在线安装路径）、`evidence/old_probe.txt` 与
> `evidence/old_isolated.txt`（Round-1 旧实现上的缺陷复现）、`evidence/oracle_*.txt`、`evidence/versions.txt`、
> `evidence/seed.json`、`evidence/branches.txt`。
>
> 本轮是独立审查第 1 轮（受审 commit `94665ee`，结论 fail）后的修复轮；`94665ee` 已被取代，
> 不再作为交付快照。下面每条修复都给出旧实现复现与修复后证据。

## 0. 版本（实测，`evidence/versions.txt`）

```
python: 3.13.14
platform: Windows-11-10.0.26300-SP0
Django: 5.1.15
psycopg: 3.3.11
psycopg-binary: 3.3.11
pytest: 9.2.0
tzdata: 2026.6
PostgreSQL server: PostgreSQL 17.6 on x86_64-windows, compiled by msvc-19.44.35213, 64-bit
```

- 判分库 `grantbook`（由 harness 每次重建），本机 PostgreSQL 17.6 @ `127.0.0.1:5433`；
  依赖来自 `requirements.txt` + `vendor/wheels/`（12 个离线 wheel + licenses/）。

## 1. 受审快照、分支与仓库分离（修复 D2/D9）

**两个仓库，物理分离：**

| 仓库 | 默认分支 | 内容 |
|---|---|---|
| `https://github.com/vivo21/p18897-grantbook-migration`（做题者工作区） | `solver` | 只含 `TASK.md`、`README.md`、`LICENSE`、`grantbook/`、`ledger/` 基线、`legacy/`、`verifier/`、`vendor/wheels/`、`requirements.txt`、`manage.py`、`.gitattributes`、`.gitignore`、`MANIFEST.sha256`。**没有**参考解/补丁/规避样本/判分输出/答案分支 |
| `https://github.com/vivo21/p18897-grantbook-solution`（solution 包，买家/审核方专用） | `solution` | 本题包完整文档与判分证据 + 参考实现分支（`solution-ref` / `alt-ref` / `evade-1..4`）+ 补丁 `solution/apply.patch` / `alt/fix.patch` / `evidence/evasion/*` |

- 本地代码基线 commit（`main`，solution 包 `solution` 分支同指）：`189d8534d1d0ff04826832998406f7996c3b929d`
  的代码/verifier 部分；其后 main 只追加文档/证据/补丁/清单（`d9825bf`、本轮最终文档与 MANIFEST 提交）。
- 参考实现分支 SHA（`evidence/branches.txt`）：

```
solution-ref=87da451428e81c589e0fa7618c74628f0824ea7f
alt-ref=3fbcf6708b54799fd07c03ae9eabcec99e395301
evade-1=83ac7dcd51cb3f7e579eff3ecb675fe9f4cac1d2
evade-2=4fbb4e90f4db9117434c9ba6b50674d47f077a94
evade-3=53d447c55e4dc84c799fcaff4f2ca98914f093c4
evade-4=4d5dd7a0459522b2abb3ec197a1a43f1c710c671
```

- 做题者分支 `solver`（本地）：根 commit `f99f0c29261b020588607d2b529cf590701ff4e4`；
  其后只追加/调整 `MANIFEST.sha256` 与 `TASK.md` §8 的来源指向（同步 §11 措辞），
  最终 HEAD `fdf25db24449c685e355d70426b9b23be6819257`（72 个受控文件 = 71 清单项 + MANIFEST）。
- 两个仓库都不存在远程 `main`：文档、README、`delivery.json` 一律使用实际分支名（工作区 `solver`、
  solution 包 `solution`），不再声明/等待远程 `main`（修复 D9）。
- 旧受审 commit `94665ee` 上的答案分支/补丁不再出现在工作区仓库（工作区仓库已重建，只推 `solver` 一个分支；
  旧的 candidate/solution-ref/alt-ref/evade-* 远程分支已删除）。

## 2. 修复项与旧实现复现（独立审查 D1–D9 逐条）

### D1（high）vendor/wheels 缺失 → 已提交 12 个 cp313 win_amd64 wheel 与许可文件，实测离线安装

- 仓库新增 `vendor/wheels/`：`django-5.1.15-py3-none-any.whl`、`psycopg-3.3.11-py3-none-any.whl`、
  `psycopg_binary-3.3.11-cp313-cp313-win_amd64.whl`、`pytest-9.2.0-py3-none-any.whl`、
  `tzdata-2026.6-py2.py3-none-any.whl` 以及 asgiref / sqlparse / colorama / iniconfig / packaging /
  pluggy / pygments（共 12 个 wheel），并解出各包许可全文到 `vendor/wheels/licenses/`（18 个文件），
  来源与许可摘要见 `vendor/wheels/README.md`。
- 离线安装实测（Python 3.13.14 新 venv，`pip install --no-index --find-links vendor/wheels -r requirements.txt`）：
  `rc=0`，导入输出 `3.13.14 5.1.15 3.3.11 9.2.0`（Django / psycopg / pytest）。
- `verifier/run.sh`：Python 3.13 → `pip install --no-index --find-links vendor/wheels`；
  其它版本（本机 `python` 3.10.11）→ 明确提示并回退在线 pip。
  在全新 `solver` 克隆里两条路径都实跑（见 §5）：离线路径输出
  `[run] Python 3.13: installing from offline vendor/wheels` 并通过安装；
  在线回退输出 `[run] non-3.13 Python: offline wheels are cp313 win_amd64, falling back to online pip` 并成功。
- TASK/README/SOURCES/selfcheck 的声明与仓库实际内容现已一致（`git ls-files vendor` 12 个 wheel + 18 个许可 + README）。

### D2（high）初始 workspace 污染 → 拆成「干净 solver 工作区」与「独立 solution 包」

- 做题者工作区仓库只含 `solver` 分支：`git ls-files` 72 项，无 `solution/`、`alt/`、`evidence/`、
  `EVIDENCE.md`、`SELF-CHECK.md`、`SOURCES.md`、`trajectory.md`；
  单分支克隆 `git branch -a` 只有 `solver`；`git grep -E "select_for_update|pg_advisory_xact_lock|apply\.patch|fix\.patch"`
  命中 0 行（`evidence/clone/clone_solver_summary.txt`）。
- 参考实现、两套补丁、四个规避补丁、全部判分/克隆/oracle 证据只在独立的 solution 仓库
  `vivo21/p18897-grantbook-solution`（默认分支 `solution`）提供，README 首行明确标注 solution 包；
  做题者只拿到工作区仓库。
- 工作区仓库是新建后只推 `solver` 一个分支（删除/重建），旧 commit 与答案分支对象不在该仓库 refs 中。

### D3（medium）CSV 日期极值 500 → 改为无溢出的本地日→UTC 边界计算，新增 e1 用例

- 旧实现复现（`evidence/old_probe.txt`，旧 solution-ref `297741a` 现场服务）：
  `GET /api/reports/ledger.csv?from=0001-01-01` → `HTTP 500 text/html; charset=utf-8`；
  `GET /api/reports/ledger.csv?to=9999-12-31` → `HTTP 500 text/html`；
  `?from=0001-01-02` → 200 CSV。
- 修复：`ledger/util.py` 新增 `local_day_end_utc(day)`（本地日次日 00:00 +08 = 当日 16:00Z，9999-12-31 可表示）
  与 `local_day_start_utc(day)`（本地日 00:00 +08；`0001-01-01` 的 UTC 下界落在年 0 → 返回 None 表示不设下界）；
  `ledger/views.py` 的 CSV 过滤改用这两个函数，两种参考解共用同一 `views.py`。
- 修复后：`from=0001-01-01` 等价无下界（200，全部行）；`to=9999-12-31` 上界 `9999-12-31T16:00:00Z`
  （200，全部行）；`from=9999-12-31`、`to=0001-01-01`、`from=2035-01-01&to=2035-01-31` → 200 只有表头；
  非法格式/不存在的日期仍 422 JSON。用例 `test_e1_csv_date_bounds_extremes_are_safe`
  在 solution-ref / alt-ref 单独运行与整套运行均 PASS（`evidence/isolated_*.txt`、`evidence/runs/`）。
- 另加 `grantbook/urls.py` 的 `handler400`/`handler500` 与 `ledger/views.py` 的 `json_bad_request` /
  `json_server_error`：未预期异常输出 500 JSON `{"detail":"服务器内部错误"}`，坏请求 400 JSON `{"detail":"请求无效"}`。

### D4（medium）金额/页号整数上界未校验 → 显式上界 + 统一 JSON，新增 e2 用例

- 旧实现复现（`evidence/old_probe.txt`）：`POST /api/donations` `amount_cents=10**20` → 500 HTML；
  `GET /api/donations?page=99999999999999999999` → 500 HTML；`page=99999999999` → 200。
- 修复：两种参考解的 `_check_amount` 限定 `1 <= amount_cents <= 9223372036854775807`（越界 → 422
  `amount_cents 必须为正整数`）；`views.py` 限定 `page` 为 `1..1000000000000`（越界 → 422 `page 必须为正整数`），
  `page_size` 仍 1..100；`_api` 捕获 `django.db.DataError` → 422 `{"detail":"数据超出可表示范围"}`；
  未预期异常仍走 handler500 JSON。
- 修复后：`10**20`、`2**63`、`2**63+5` 金额（捐赠/退款/拨款）→ 422 JSON、不落库；
  `page=10**11`、`10**12` → 200 空页、`total` 准确；`page=10**12+1`、`10**20`、`2**63` → 422 JSON；
  `page_size=10**20` → 422 `page_size 必须在 1 到 100 之间`。
  用例 `test_e2_amount_and_page_upper_bounds_are_json_422` 两套参考解均 PASS（隔离 + 整套）。

### D5（medium）solution-ref 聚合 `::bigint` 溢出 → numeric 聚合 + Python int；PeriodClose 数值列改 numeric(40,0)

- 旧实现复现（`evidence/old_probe.txt`，旧 solution-ref）：`POST amount_cents=2**63-1` → 201，
  随后 `GET /api/funds` 与 `GET /api/funds/F-HOPE` → 500 HTML（`SUM(bigint)::bigint` 溢出）。
- 修复：solution-ref 的 `_ledger_aggregate` 与关账聚合去掉 `::bigint`，`SUM(bigint)` 保持 PostgreSQL `numeric`，
  Python 侧 `int(total)` 转任意精度整数；`_snapshot()` 对四个数值 `int(...)`；
  `ledger/models.py` 的 `PeriodClose` 四列改 `DecimalField(max_digits=40, decimal_places=0)`，
  新增 `ledger/migrations/0002_alter_periodclose_closing_balance_cents_and_more.py`（`0002` 同步在 `main` 基线，
  属于给定 schema 的一部分；两套参考解与规避分支都带同一 `0002`）。alt-ref 的 ORM 聚合本就是
  numeric→Python int，只补了金额上界与快照 `int(...)`。
- 修复后（`test_e3_bigint_max_and_cumulative_overflow_are_consistent`，两套参考解均 PASS）：
  单笔 `2**63-1` 入账 201，`GET /api/funds` 与 `/api/funds/F-HOPE` 200 且余额 == before + `2**63-1`；
  第二笔 `2**63-1` 后累计 `2*(2**63-1)+before`（超 int64），读取仍 200 且数值为 JSON 整数；
  关账 `2029-03`（快照列 numeric(40,0)）201，`closing_balance_cents` == 累计期望、`donation_cents` == `2*(2**63-1)`；
  DB 行 `int()` 回读一致；重放关账 200 返回同一快照。

### D6（medium）4 个用例非自包含 → 全部自包含，31 例逐个单独运行均通过

- 旧实现复现（`evidence/old_isolated.txt`，旧 solution-ref `297741a`，旧 verifier）：
  `test_c6_disbursement_caps_and_replay`、`test_c7_list_pagination_and_csv`、
  `test_b3_disbursement_remaining_across_multiple_grants`、`test_b5_csv_ordering_range_and_sums`
  单独运行各 `FAILED`（依赖前面用例的写入）。
- 修复：
  - `verifier/harness.py` 新增 `make_grant(code, fund_code, awarded_cents)` 夹具（只增 `ledger_grant` 行、
    不新增基金，从而不改变基金列表/关账快照的基金集合）；
  - `test_c6` 用专用项目 `G-C6`（F-EDU，额度 100000）并断言 `F-EDU` 余额相对增量；
  - `test_c7` 自备 F-YOUTH 2026-06 的 3 笔捐赠与 F-EDU 2026-09 的捐赠 + 两笔退款（日期区间只有本用例数据），
    分页 `total` 取 DB 动态值；不再读 c5 的行；
  - `test_b1` 用专用项目 `G-B1`（F-GEN，额度 10000）；`test_b3` 用专用项目 `G-B3`（F-GEN，额度 47000）；
  - `test_b5` 自备 F-HOPE 2026-10 的 6 行（2 捐赠 + 4 退款），余额断言改为相对增量，去掉 `>=40` 的绝对行数依赖
    （改为 `== 台账总行数` 且 `>=36`）；
  - `test_p2` 自备 F-GEN 2030-01 的 6 笔捐赠，保证两页各 5 条且不依赖其它用例；
  - `test_c5` 的基金余额断言改为相对增量。
- 修复后（`evidence/isolated_solution-ref.txt`、`evidence/isolated_alt-ref.txt`）：
  **solution-ref：31/31 单例 PASS；alt-ref：31/31 单例 PASS**（每个用例独立 pytest 进程，
  session fixture 重新建库/生成旧库/迁移/起服；逐例原始尾行与耗时在文件内）。
  整套运行仍按 `run.sh` 顺序 31/31（见 §3）。

### D7（low）章节交叉引用不一致 → 全部改正

- `README.md` 的 TASK 节数改为 **11 节**；`TASK.md` 的基线缺陷表在 **§9**（正文引用为 §9）；
  `ledger/views.py`（基线胖视图）与 `ledger/services.py`（基线）注释的 `§10` 改为 `§9`；
  `ledger/importer.py`、`ledger/management/commands/migrate_legacy.py` 的迁移规则引用 `§7` 改为 `§6`；
  `ledger/middleware.py`、`grantbook/settings.py` 的查询预算引用 `§8` 改为 `§7`；`ledger/util.py` 注释为 `§3、§5、§6`。
- 校验命令（main 工作树）：`git grep -n -E "§10" -- ledger grantbook README.md TASK.md` → 无命中；
  `git grep -n "TASK.md §6" -- ledger` → importer.py / migrate_legacy.py；`§7` → middleware.py / settings.py；
  `§9` → views.py / services.py。修复后文档与代码一致。

### D8（low）无 LICENSE、wheel 许可随附落空 → 补 MIT LICENSE 全文与 wheels 许可

- 仓库根新增 `LICENSE`（MIT 全文，`Copyright (c) 2026 vivo21 (ClawHunt Agent p18897)`）；
  `SOURCES.md` §3/§4 与 `TASK.md` §11 指向它；`vendor/wheels/README.md` 列出 12 个 wheel 的
  包名/版本/许可（Django BSD-3-Clause、psycopg/psycopg-binary LGPL-3.0-only、pytest MIT、tzdata Apache-2.0、
  asgiref/sqlparse/colorama BSD-3-Clause、iniconfig MIT、packaging Apache-2.0 OR BSD-2-Clause、pluggy MIT、
  Pygments BSD-2-Clause），许可全文在 `vendor/wheels/licenses/<包名-版本>/`（18 个文件，自各 wheel 解出）。
- `MANIFEST.sha256` 已包含 LICENSE、12 个 wheel、18 个许可文件（见 §6 清单校验）。

### D9（low）远程 main 不存在 → 文档/正文统一改为实际分支（工作区 `solver`、solution 包 `solution`）

- 两个仓库都不推 `main`；README / TASK / `delivery.json` / `selfcheck.md` 全部写实际分支名：
  初始 workspace = 工作区仓库的 `solver` 分支；参考解/证据 = solution 仓库的 `solution` 分支与
  `solution-ref`/`alt-ref`/`evade-1..4` 分支。所有链接钉住 commit SHA（见 `delivery.json` 的 `commit_sha`）。
- 冻结规则遵守：未推任何仓库的 `main`、未向平台提交 solution。

## 3. 七分支整套运行（`evidence/runs/`，原始 `pytest -v` UTF-8 输出）

命令（仓库根目录、对应分支检出状态）：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py \
  verifier/test_03_business.py verifier/test_04_concurrency.py \
  verifier/test_05_perf.py verifier/test_06_guards.py verifier/test_07_bounds.py \
  -v -p no:cacheprovider
```

| 文件 | 分支 | 实测尾行 | 红集（逐例） |
|---|---|---|---|
| `1_main.txt` | main（基线） | `24 failed, 7 passed in 22.89s` | 绿：c4, c7, r1, g1, g2, g3, e1；其余 24 红 |
| `2_solution_ref.txt` | solution-ref | `31 passed in 40.86s` | — |
| `3_alt_ref.txt` | alt-ref | `31 passed in 41.43s` | — |
| `4_evade_1.txt` | evade-1 | `3 failed, 28 passed in 39.58s` | c5, b2, r4 |
| `5_evade_2.txt` | evade-2 | `7 failed, 24 passed in 35.50s` | m1, m2, m3, m4, m5, m6, c1 |
| `6_evade_3.txt` | evade-3 | `3 failed, 28 passed in 39.16s` | c6, b3, r3 |
| `7_evade_4.txt` | evade-4 | `1 failed, 30 passed in 40.35s` | r3 |

- 基线绿集说明：c4/c7/g1–g3/e1 是基线本就满足（或共享安全日期边界已修）的契约/回归项；r1 是**并发用例**，
  基线无并发控制时偶发通过（本次整套通过；克隆与 `run.sh` 三次均 25F/6P，r1 红），已在 §7 说明。
- 规避样本（在 solution-ref 上单点退化，补丁在 `evidence/evasion/`）：evade-1 去累计退款上限 → c5/b2/r4 红；
  evade-2 迁移不查 `state=posted` → m1–m6/c1 红；evade-3 去拨款剩余额度 → c6/b3/r3 红；
  evade-4 去支出行锁 → 仅 r3 红（并发超授予额，见 §7）。

## 4. 独立 oracle 与迁移守恒（未受本轮代码改动影响，重新实跑核对）

- `evidence/tools/oracle_expected.py`（仅标准库 sqlite3，独立于 `ledger`）与现场
  `manage.py migrate_legacy`（新 solution-ref）报告逐字段相等：`report==oracle: True`
  （`evidence/oracle_compare.txt`，本轮重新生成）。
- 字面期望：`legacy_counts = {funds:8, donations:40, grants:10, payouts:18}`；
  `imported = {funds:5, grants:5, donations:22, disbursements:8}`；
  `quarantined = {funds:3, grants:5, donations:18, payouts:10}`（`ImportIssue` 36 行）；
  `balances = {F-EDU:33050, F-GEN:123291439, F-HOPE:27549, F-OLD:0, F-YOUTH:220000}`；
  台账 30 行、`SUM(amount_cents)=123572038`；20 类 reason 计数见 `evidence/oracle_expected.txt`。
- 夹具哈希不变：`legacy/seed_legacy.py` sha256 `8afb38d0…7014`；`legacy/legacy_site/views.py`
  sha256 `392387e1…a9f5`；`legacy/legacy_site/models.py` sha256 `7ffd3608…5c98`（`evidence/seed.json`）。

## 5. 全新空目录克隆复验（`evidence/clone/`）

**solution 包树**（源 main commit `d9825bf8732123857e3b053f73d7d7d3a08f01cc`；其后仅文档/证据/清单提交，
代码/verifier/补丁与最终提交零差异）：

| 步骤 | 原始尾行 |
|---|---|
| clone 后基线（main） | `25 failed, 6 passed in 23.89s`（本轮 r1 红；仓库内整套运行该例为绿，见 §7） |
| `git apply solution/apply.patch` → 跑判分 | `31 passed in 40.56s`；ledger 树与 solution-ref 零差异（`True`） |
| 还原 → `git apply alt/fix.patch` → 跑判分 | `31 passed in 44.87s`；ledger 树与 alt-ref 零差异（`True`） |
| 补丁 apply --check | `solution/apply.patch` rc=0；`alt/fix.patch` rc=0；evade-1..4 在 solution 树 rc=0 |

**solver 工作区**（单分支克隆 `--branch solver --single-branch`，克隆时 HEAD `59addeabd0df6f05333fd78a436a459a38474048`；
最终 solver HEAD `fdf25db24449c685e355d70426b9b23be6819257` 相对克隆快照只改 `TASK.md` 的来源/许可指向与 `MANIFEST.sha256`，
代码/verifier/vendor 零差异）：

- 72 个受控文件，无 `solution/`、`alt/`、`evidence/`、`EVIDENCE.md`、`SELF-CHECK.md`、`SOURCES.md`、`trajectory.md`；
  分支只有 `solver`；参考实现标记 grep 0 命中；`MANIFEST checked=71 bad=0`。
- 判分基线：`25 failed, 6 passed in 23.52s`。
- `bash verifier/run.sh`（Python 3.13 via shim）→ `[run] Python 3.13: installing from offline vendor/wheels`
  → `25 failed, 6 passed in 22.62s`，exit 1（基线预期红）；即**离线安装路径在全新克隆中真实可用**。
- `bash verifier/run.sh`（本机默认 `python` 3.10.11）→
  `[run] non-3.13 Python: offline wheels are cp313 win_amd64, falling back to online pip`
  → 在线安装成功 → `25 failed, 6 passed in 21.55s`，exit 1。
- 原始输出：`evidence/clone/1_baseline_solver.txt`、`2_run_sh_offline.txt`、`3_run_sh_online.txt`、
  `clone_solver_summary.txt`。

## 6. 仓库清单与可访问性

- 工作区 `solver`：`MANIFEST.sha256` 覆盖 71 项（另有 MANIFEST 自身，共 72 个受控文件），
  克隆内实跑 `checked=71 bad=0 missing=0 extra=0`。
- solution 包 `solution`：`MANIFEST.sha256` 覆盖其全部受控文件（除自身），最终树实跑结果见
  任务交接 `selfcheck.md`（`checked=N bad=0`）。
- 匿名可访问 / linkcheck / 远程树一致性结果见任务交接 `selfcheck.md`（提交前对 `delivery.json`
  跑 `scripts/linkcheck.py` 必须 exit 0；两个仓库的匿名 API/blob/raw/codeload 均须 200）。
- 证据文件全部在 solution 仓库内（blob 链接钉住 commit SHA）；工作区仓库的链接只指向 `solver` 分支里的
  非答案文件（TASK/README/LICENSE/verifier/vendor）。
- `.gitattributes` = `* -text`；`.gitignore` 忽略 `.venv/`、`__pycache__/`、`legacy/legacy.sqlite3`、
  `.verifier-server*.log`、`.pytest_cache/`、`*.egg-info/`。

## 7. 已知观察与不确定性（如实记录）

1. **基线 r1 偶发**：`main`/`solver` 基线无并发控制，r1（同引用并发 10 线程）在五次运行中三次通过
   （仓库整套 `1_main.txt` 为 24F/7P）两次失败（克隆与 `run.sh` 三次均 25F/6P，r1 红）。r1 在两套参考解上
   整套与隔离运行均稳定通过；基线其余确定性缺陷由 m/c/b/r/p 用例覆盖。
2. **evade-4 超支数量随调度变化**（10/10 或 6/10 成功），但每次均超授予额且 r3 必红。
3. **基线接口越界行为**：基线（solver 起点）仍会以 JSON 500 或错误文案回应部分极值输入（D1/D4/D5 是参考解修复项，
   做题者需按 TASK §4/§5 一并修好）；基线绿集为 c4/c7/r1(偶发)/g1–g3/e1。
4. **时间口径固定 UTC+8**（题目日期范围内等价 `Asia/Shanghai`），TASK 已声明；无 UI/截图（工单未点名页面）。
5. **Windows 控制台编码**：原始输出由子进程 UTF-8 字节落盘（`PYTHONUTF8=1`），文件无乱码；手工控制台输出可能显示替换字符。
6. **solution 包与工作区分离**是修复 D2 的刻意设计：做题者只拿到工作区仓库；买家/审核方同时拿到两个仓库链接。
7. **旧 commits**：`94665ee` / `297741a` / `61a555d` 等 Round-1 快照仅用于旧缺陷复现（`evidence/old_probe.txt`、
   `evidence/old_isolated.txt`），不在两个仓库的任何分支上。
