# EVIDENCE —— p18897 grantbook 题包验证记录（v4 / 订单消息 #6182；下方 Round 3 为历史保留）

> 记录口径（SOP R2）：命令 + 原始输出 + 版本 + commit SHA。
> 原始输出都在本仓库：`evidence/runs/`（七分支 32 例 pytest -v）、`evidence/isolated_*.txt`（32 例逐例隔离）、
> `evidence/clone/`（全新克隆复验：solution 树与 solver 工作区、离线/在线 run.sh）、`evidence/old_probe_r3.txt`
> （Round-2 旧参考解上的 API 时间极值 500 复现）、`evidence/old_probe.txt` 与 `evidence/old_isolated.txt`
> （Round-1 旧实现的 D3/D4/D5/D6 复现）、`evidence/oracle_*.txt`、`evidence/versions.txt`、`evidence/seed.json`、
> `evidence/branches.txt`。
>
> 本轮是独立审查第 2 轮（受审 commit `ba7778a…`，结论 fail，5 条缺陷）后的修复轮；`ba7778a` 已被取代。
> 每一处改动都给出旧实现复现与修复后证据。

## v4（2026-12-30，订单消息 #6182）：Linux 四位年份输出

### v4.1 问题与根因

- 买家复验：Linux、Python 3.12、PostgreSQL 17.6 下两套解均 31/32；`test_07_bounds.py` 的 e4
  把 `0001-01-01T00:00:00Z` 返回为 `1-01-01T00:00:00Z`。
- 根因：共享 `ledger/util.py` 的 `iso_z` 用 `strftime("%Y-%m-%dT%H:%M:%S")`、`local_period`
  用 `strftime("%Y-%m")`；Linux/glibc 的 `%Y` 对年 < 1000 不补零。Windows（MSVC）补零，所以
  v1–v3 在本机是 32/32，在 Linux 上 e4 失败（API 时间与期间两处断言）。
- 同类第三处：`ledger/views.py` 的 CSV「发生日期」也用 `strftime("%Y-%m-%d")`，同根因，
  一并修复。

### v4.2 修改（两套解共享 + 两仓同步）

- `ledger/util.py`：`iso_z` 改为 `"%04d-%02d-%02dT%02d:%02d:%02d"`；`local_period` 改为
  `"%04d-%02d"`；新增 `local_date_str(dt)` → `"%04d-%02d-%02d"`。全文件不再用 `strftime` 输出年份。
- `ledger/views.py`：CSV 的 `local_date = local_date_str(occurred_at)`（两边删去不再使用的 `CST` 导入）。
- `evidence/tools/oracle_expected.py`：`period_of` 同样改为显式四位格式（与运行时一致）。
- `verifier/test_07_bounds.py`：e4 在年 1/9999 边界后新增 CSV 日期断言：`from=0001-01-01&to=0001-01-02`
  的「发生日期」必须包含 `0001-01-01` 且全部匹配 `^\d{4}-\d{2}-\d{2}$`；仍为 7 文件 32 例。
- `TASK.md`：版本行改 v4；§3 写明时间输出年份固定四位零填充、不依赖平台 `strftime("%Y")`；
  §4 写明 CSV 发生日期四位（0001 写作 `0001-01-01`）；§8 e 行补充年 1/9999 的 API 与 CSV 四位输出。
- `evidence/tools/year_format_check.py`：新增 7 组边界（年 1/31/999/1000/9999 与 UTC+8 跨年）自检；
  Windows 与 Linux CI 均 `year_format_check: 7/7 OK`。
- 分支覆盖：`solution`（main，基线+文档/补丁/证据）、`solution-ref`、`alt-ref`、`evade-1..4`、
  `solver` 全部提交同一 util/views 修复（`solver` 不含 evidence/oracle 与答案资产）。

### v4.3 实测（命令 + 原始输出 + 版本 + SHA）

命令（Windows 仓库根目录、对应分支检出）：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py verifier/test_03_business.py \
  verifier/test_04_concurrency.py verifier/test_05_perf.py verifier/test_06_guards.py verifier/test_07_bounds.py \
  -v -p no:cacheprovider
```

| 分支 | commit（运行时 HEAD） | 原始输出 | 尾行 |
|---|---|---|---|
| solution / main 基线 | `037e46409536c10f37bdb9dc4ff50948dc341c1a` | `evidence/runs-v4/main.txt` | `26 failed, 6 passed in 13.68s` |
| solution-ref | `d37d7a58abcbb0b076bd1b5635cab46b7da97d4e` | `evidence/runs-v4/solution-ref.txt` | `32 passed in 24.59s` |
| alt-ref | `2f9fffe5b46d480906ced329ff3cb8054d668bbd` | `evidence/runs-v4/alt-ref.txt` | `32 passed in 24.95s` |
| evade-1 | `91abcb5621d6d5c45c804c6f600e9725e9364c28` | `evidence/runs-v4/evade-1.txt` | `3 failed, 29 passed in 24.05s`（c5 b2 r4） |
| evade-2 | `2fe36db54abc4d3e56dbefce547c748287eb8480` | `evidence/runs-v4/evade-2.txt` | `7 failed, 25 passed in 22.29s`（m1–m6 c1） |
| evade-3 | `ff036e7b067f1810637500b01ceb0cf065aa8983` | `evidence/runs-v4/evade-3.txt` | `3 failed, 29 passed in 25.53s`（c6 b3 r3） |
| evade-4 | `da6e9d30599b5d15d43e5deb1f8ffcafad28e5b5` | `evidence/runs-v4/evade-4.txt` | `1 failed, 31 passed in 25.96s`（r3） |

e4 在两套解整套运行中 PASSED（Windows）；新增的 CSV 年 1 断言随 e4 在同一进程内通过。
本机版本 `evidence/versions-v4.txt`：Python 3.13.14 / Django 5.1.15 / psycopg 3.3.11 /
pytest 9.2.0 / tzdata 2026.6 / PostgreSQL 17.6（win x64）。

### v4.4 Linux CI（买家同环境：Linux / Python 3.12 / PostgreSQL 17.6）

- 工作流 `.github/workflows/linux-verify.yml`；运行
  https://github.com/vivo21/p18897-grantbook-solution/actions/runs/52587002616
  （同一推送的 run 52587001588 同样 success）。
- 实测（原始日志 `evidence/linux-ci/solution-ref.log`、`alt-ref.log`；摘要在 `summary.txt`）：
  - Python 3.12.16；Django 5.1.15；psycopg 3.3.11；pytest 9.2.0；
    PostgreSQL 17.6 (Debian 17.6-2.pgdg13+1) on x86_64-pc-linux-gnu。
  - `solution-ref` checkout `d37d7a58abcbb0b076bd1b5635cab46b7da97d4e`：`32 passed in 7.51s`。
  - `alt-ref` checkout `2f9fffe5b46d480906ced329ff3cb8054d668bbd`：`32 passed in 7.44s`。
  - 两 job 的 `Year-format self-check (no DB)` 均 `year_format_check: 7/7 OK`。
- 说明：第一次 CI 因 `year_format_check.py` 里年 31 的 `datetime(12, 31, 31)` 参数顺序写反在
  self-check 步失败（run 52586470012）；修正为 `datetime(31, 12, 31)` 后重跑成功。

### v4.5 补丁与全新克隆（`evidence/clone-v4/`）

- `solution/apply.patch` 与 `alt/fix.patch` 从 v4 树重新生成（`git diff main <branch> -- ledger/importer.py
  ledger/services.py ledger/views.py`），`git apply --check` rc=0。
- 全新匿名 HTTPS 克隆 `solution` 分支（clone HEAD `037e46409536c10f37bdb9dc4ff50948dc341c1a`，
  即 v4 文档/证据提交前的 main）：
  - 基线 `26 failed, 6 passed in 16.04s`（`1_baseline_solution.txt`）；
  - `git apply solution/apply.patch` rc=0 → `32 passed in 29.41s`（`2_solution_ref_via_patch.txt`），
    `ledger/` 与 `solution-ref` 零差异；
  - 还原 → `git apply alt/fix.patch` rc=0 → `32 passed in 26.94s`（`3_alt_ref_via_patch.txt`），
    `ledger/` 与 `alt-ref` 零差异；
  - evade-1..4 补丁在 solution-ref 树上 `git apply --check` 全 rc=0。
  - 说明：clone 的 main HEAD 之后的提交只新增 BID-TRACE/README/EVIDENCE/SELF-CHECK/evidence/
    MANIFEST/workflow（代码、verifier、补丁树无差异）。

### v4.6 签约材料四项与当前包的对应（买家要求“附证据 + 确认调整记录位置”）

- 详见仓库根 `BID-TRACE.md` 与原始命令输出 `evidence/bid/four_items_check.txt`：
  - roombook 33 例 → 当前 GrantBook **32 例**（7 文件 m6/c7/b5/r5/p2/g3/e4）→ **无对应**；
  - done=25 → 当前包 `done` / `legacy_done` 在运行时/迁移/判分器/TASK **0 命中**，种子为
    8 基金/40 捐赠/10 项目/18 支出 → **无对应**；
  - 并发成功 1 → 当前 `r1` 同引用 10 并发 = **1×201 + 9×200**、`ledger_donation`/`ledger_ledgerentry`
    各 1 行；`r2` 冲突载荷 = **1×201 + 9×409**；`r5` 并发关账 = **1×201 + 5×200** → **同形对应（业务不同）**；
  - 查询≤4 → 当前仅 `GET /api/donations` 第一/第二页 **≤4 条 SQL**（p2）与“列表 ≤4”同形；
    基金列表/详情 ≤5（p1），没有“详情 ≤2 / 月统计 1 条聚合” → **部分对应**。
- **已确认调整记录：不存在**。平台订单线程 events 仅 5 条（posted → bid 109995 accepted →
  chosen → sent v1 → message #6182），订单消息 `total=1`，工作间 `entries=[]`、无 canvas；
  v3 及之前的两仓文档与历史从未记录 roombook→GrantBook 的调整。四项都不能写成“已确认调整”。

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

- 判分库 `grantbook`（harness 每次重建），本机 PostgreSQL 17.6 @ `127.0.0.1:5433`；
  依赖来自 `requirements.txt` + `vendor/wheels/`（12 个离线 wheel + 16 个许可文件 + README，见 §6）。

## 1. 受审快照与分支（Round 3）

**两个仓库，物理分离（做题者只拿工作区仓库）：**

| 仓库 | 默认分支 | 内容 |
|---|---|---|
| `https://github.com/vivo21/p18897-grantbook-migration`（做题者工作区，public） | `solver` | `TASK.md`、`README.md`、`LICENSE`、`grantbook/`、`ledger/` 基线、`legacy/`、`verifier/`、`vendor/wheels/`、`requirements.txt`、`manage.py`、`.gitattributes`、`.gitignore`、`MANIFEST.sha256`。无参考解/补丁/规避样本/判分输出/答案分支 |
| `https://github.com/vivo21/p18897-grantbook-solution`（solution / 判分包，public，买家/审核方专用） | `solution` | 完整题包文档与判分证据 + 参考实现分支 + 补丁 `solution/apply.patch` / `alt/fix.patch` / `evidence/evasion/*` |

- 工作区 `solver`（本轮）：根 commit `fc7717b5f3eb33d7317288030a83c1e889ff34f8`，加 `MANIFEST.sha256`
  后 HEAD **`76f7ad4d25ddad444e65fd69882a701810574785`**（72 个受控文件 = 71 清单项 + MANIFEST；
  `checked=71 bad=0`）。
- solution 包代码基线（共享代码/verifier 提交，其后 main 只加文档/证据/补丁/清单）：
  `fcc68d2732a1831f9b02c8f032cc78c27526a868`；本轮克隆复验的 main 快照：`9ff4e2b623867ceacc9acf816e21667b3c5f6b97`
  （代码/verifier/补丁/旧夹具/vendor 与最终 `solution` HEAD 零差异，最终 HEAD 仅再改文档/证据/清单与 MANIFEST；
  最终 commit SHA 见 `delivery.json` 的 `commit_sha` 与任务交接 `selfcheck.md`）。
- 参考实现分支 SHA（`evidence/branches.txt`）：

```
solution-ref=bd74cd0385c1556453e7eb26d868bbc42e06a385
alt-ref=8cc426b35733d58f5d98a153bc2f3ad1ee33955a
evade-1=22e5b2c3fb6f4dacf83dc82de341d574c50a4a9a
evade-2=447abc61fff145461dbf5572cff0bf295f0af15e
evade-3=90cbeaa178b37ed9579a98c1380609d983e699ec
evade-4=eb3109a5b8418d54ff922a641f74a3d4d520c205
```

- 两个仓库均**没有**远程 `main`：文档/正文一律使用实际分支 `solver` / `solution`；旧 Round-1 公开仓库
  已改名 `vivo21/p18897-grantbook-migration-archive` 并设 private（匿名 404），不在 delivery 中引用。
- 参考实现分支的 git 历史：`solution-ref` / `alt-ref` / `evade-*` 由新的 `main` 基线派生，
  历史中**包含 Round-1 的 main 提交 `94665ee` 作为祖先**（`git log --oneline` 可见；`git cat-file -t 94665ee`
  → commit）；旧参考实现提交 `297741a`（Round-1 solution-ref）与 `61a555d`（Round-1 alt-ref）不在当前对象库；
  Round-2 的参考提交 `87da4514` / `3fbcf670` 仍在对象库并可由 SHA 访问（本轮旧缺陷复现用）。
  工作区仓库的 `solver` 是 orphan 独立历史，不含 `94665ee` 或任何旧提交/答案对象（单分支克隆 `git log`
  只有 solver 自身提交）。

## 2. Round-3 修复项（独立审查第 2 轮 D1–D5 逐条：缺陷 → 修改 → 测试证据）

### D1（medium，R3 自述不一致）许可文件数的旧声明（写 18）与实际（16）

- 事实核对（本轮实测）：`git ls-files vendor/wheels` = **29** 个文件 = 12 个 `.whl` + `vendor/wheels/README.md`
  + `vendor/wheels/licenses/` 下 **16** 个许可文件（`git ls-files vendor/wheels/licenses` 16 行）。
- 修改：`README.md`、`EVIDENCE.md`、`SELF-CHECK.md`、`TASK.md`（如涉及）、任务交接 `selfcheck.md` 与
  `delivery.json` 的 `solution_text` 中所有把许可文件数写成 18 的旧声明统一改为 **16**；保留「12 个 wheel」不变；
  两个仓库重新生成 `MANIFEST.sha256`（solver 71 项；solution 新清单 110 项，见 §6）。
- 证据：`git ls-files vendor/wheels | Measure-Object -Line` = 29；`git ls-files vendor/wheels/licenses` = 16；
  当前声明核对：`grep -n "16 个许可" README.md EVIDENCE.md SELF-CHECK.md SOURCES.md TASK.md` 均命中 16 的表述；
  除本节历史说明（写旧值 18）外，两个仓库与 delivery/selfcheck 没有把数量声明为 18 的现行文本。

### D2（medium）两套参考解对格式合法的 API 极值时间戳返回 500 JSON

- 旧实现复现（Round-2 commit：solution-ref `87da4514`、alt-ref `3fbcf670`；`evidence/old_probe_r3.txt`，
  现场起服实测，两套一致）：

```
POST /api/donations received_at=0001-01-01T00:00:00+08:00 -> HTTP 500 application/json {"detail":"服务器内部错误"}
POST /api/donations received_at=0001-01-01T00:00:00+05:00 -> HTTP 500 application/json
POST /api/donations received_at=9999-12-31T23:59:59-08:00 -> HTTP 500 application/json
POST /api/donations received_at=9999-12-31T23:59:59Z       -> HTTP 500 application/json
POST /api/donations received_at=9999-12-31T16:00:00Z       -> HTTP 500 application/json
POST /api/donations received_at=0001-01-01T00:00:00Z       -> HTTP 201（边界可接受）
POST /api/donations received_at=0001-01-02T00:00:00+08:00 -> HTTP 201
POST /api/donations received_at=9999-12-31T10:00:00+08:00 -> HTTP 201
POST /api/donations/<id>/refund refunded_at=9999-12-31T23:59:59Z       -> HTTP 500
POST /api/donations/<id>/refund refunded_at=0001-01-01T00:00:00+08:00 -> HTTP 500
POST /api/grants/G-OPEN/disbursements paid_at=9999-12-31T23:59:59Z       -> HTTP 500
POST /api/grants/G-OPEN/disbursements paid_at=0001-01-01T00:00:00+08:00 -> HTTP 500
```

- 修改（共享 `ledger/util.py`，两套参考解与全部代码分支都由同一份 util 继承）：
  - `parse_iso_tz(value)`：解析并带时区后，先 `astimezone(UTC)`、再 `utc.astimezone(CST)`（会计期间），
    任一步 `OverflowError`/`ValueError` → 返回 `None`；调用方 `_check_time` 统一报
    422 `<字段> 必须是包含时区的 ISO8601 时间`；
  - `parse_legacy_timestamp(text)`：整体 `try` 捕获 `ValueError`/`OverflowError`，并验证 UTC+8 可表示；
    越界旧行 → `None` → 迁移按 `bad_timestamp` 隔离（不给 importer 抛异常）；
  - `TASK.md` §5.1 与 §10 写明 API 时间戳可表示范围（UTC 与 UTC+8 会计期间都必须在年 1..9999）与
    可接受/拒绝示例；`verifier/test_07_bounds.py` 新增 `test_e4_api_extreme_timestamps_are_422_json_not_500`
    （verifier 7 文件 31→**32 例**；`run.sh` 同步）。
- 修复后（`evidence/runs/2_solution_ref.txt`、`3_alt_ref.txt`、`evidence/isolated_*.txt`）：
  - 5 个拒绝输入（`0001-01-01T00:00:00+08:00`、`0001-01-01T00:00:00+05:00`、
    `9999-12-31T23:59:59-08:00`、`9999-12-31T23:59:59Z`、`9999-12-31T16:00:00Z`）→ **422 JSON**
    `{"detail": "received_at 必须是包含时区的 ISO8601 时间"}`，`ledger_donation`/`ledger_ledgerentry` 0 行；
  - 4 个可接受边界 `0001-01-01T00:00:00Z`（期间 `0001-01`）、`0001-01-01T07:59:59Z`、`9999-12-31T15:59:59Z`
    （期间 `9999-12`）、`9999-12-31T10:00:00+08:00`（UTC 输出 `9999-12-31T02:00:00Z`）→ **201**，
    台账 `period` 分别为 `0001-01` / `9999-12`；列表页（最新 5 条）与 `GET /api/funds/F-HOPE` 200；
  - 退款：两个越界 `refunded_at` → 422 JSON 且不落库；`refunded_at=0001-01-01T00:00:00Z` → 201，期间 `0001-01`；
  - 拨款：两个越界 `paid_at` → 422 JSON 且不落库；`paid_at=9999-12-31T10:00:00+08:00` → 201，期间 `9999-12`。
  - e4 在 solution-ref / alt-ref 整套与逐例隔离运行均 PASS。

### D3（low）`legacy/README.md` 仍把迁移规则指向 TASK.md §7（实际 §6）

- 修改：`legacy/README.md` 最后一行 `TASK.md §7` → `TASK.md §6`；该文件在共享基线 `main` 上修改，
  `solver` 工作区与 `solution-ref` / `alt-ref` / `evade-*` 全部由新 `main` 重建而继承。
- 证据：`git show main:legacy/README.md` 与 `git show solver:legacy/README.md` 末行均为
  `旧表的字段与每条异常行的处置规则见仓库根目录 TASK.md §6。`；`git grep -n "§7"` 的剩余命中只有
  TASK §7（性能契约）在 settings.py / middleware.py 的注释以及 EVIDENCE/SELF-CHECK 中对这一节的引用，
  迁移相关文件（`ledger/importer.py`、`migrate_legacy.py`、`legacy/README.md`）均为 `§6`。

### D4（low）EVIDENCE 两处自述与历史/运行记录不一致

- 修改：本节 §1 已按事实重写旧 commit 所在仓库/分支说明（见上：「参考实现分支的 git 历史……」）；
  下面按实际运行清单重写基线 r1 的通过/失败次数，不再出现自相矛盾的合计。
- **基线 r1（同引用并发 10 线程）运行清单（按 `evidence/` 原始文件）**：
  - Round-2（当时 31 例）共 5 次基线运行：仓库整套 `evidence/runs/1_main.txt`（当时版本）`24 failed, 7 passed`
    → r1 **通过**；solution 克隆基线 `25 failed, 6 passed` → r1 失败；solver 克隆基线、solver `run.sh` 离线、
    solver `run.sh` 在线回退三次均 `25 failed, 6 passed` → r1 失败。合计 **1 次通过 / 4 次失败**。
  - Round-3（本轮 32 例）共 5 次基线运行：仓库整套 `evidence/runs/1_main.txt` `26 failed, 6 passed in 19.50s`
    → r1 失败；solution 克隆基线 `26 failed, 6 passed in 19.44s` → r1 失败；solver 克隆基线
    `26 failed, 6 passed in 19.45s` → r1 失败；solver `run.sh` 离线 `26 failed, 6 passed in 20.34s` → r1 失败；
    `run.sh` 在线回退 `26 failed, 6 passed in 17.04s` → r1 失败。合计 **0 次通过 / 5 次失败**。
  - 说明：基线没有并发控制，r1 属其偶发项（Round-2 仓库整套通过一次，其余及本轮全部失败）；两套参考解
    在整套与 32 例逐例隔离下 r1 均稳定通过。`selfcheck.md` 记录同一清单。

### D5（low）`solution-ref` / `alt-ref` 分支携带 Round-1 旧 README（28 例 / main / 旧 SHA / `::bigint`）

- 修改：`solution-ref`、`alt-ref`、`evade-1..4` 的顶层 `README.md` 全部替换为代码分支短说明
  （`solution-ref` 写明参考实现 A 的代码差异、与 `solution` 分支文档/补丁对应、32 例整套与逐例隔离 32/32；
  `alt-ref` 写明参考实现 B 的咨询锁/ORM 聚合机制；`evade-N` 写明单点退化与预期红集），
  完整文档仍在 `solution` 分支。旧 28 例/旧 SHA/`::bigint` 描述已不存在于这些分支的 README。
- 证据：`git show solution-ref:README.md`、`git show alt-ref:README.md`、`git show evade-1..4:README.md`
  首行与正文；`git grep -n "28 例\|23 failed, 5 passed\|78650cb\|::bigint" solution-ref alt-ref evade-1 evade-2 evade-3 evade-4 -- README.md`
  无命中。

## 3. 前两轮已修项现状（回归核对，本轮实测未退化）

| 项 | 现状与证据 |
|---|---|
| 离线 wheels（R1-D1） | `vendor/wheels/` 12 wheel + 16 许可 + README；Python 3.13.14 新 venv 离线 `pip install --no-index --find-links vendor/wheels -r requirements.txt` rc=0；solver 克隆 `run.sh` 3.13 离线与 3.10 在线回退均实跑（§5） |
| 仓库分离（R1-D2） | 工作区远程只有 `solver` 单分支（72 文件、无答案文件、参考标记 grep 0）；旧公开仓库已 private 化改名；参考解只在 solution 包 |
| CSV 日期极值（R1-D3） | e1 PASS（from=0001-01-01 / to=9999-12-31 200；非法日期 422 JSON） |
| 金额/页号上界（R1-D4） | e2 PASS（10^20/2^63/10^12+1 等 422 JSON；10^11/10^12 200 空页） |
| 聚合溢出（R1-D5） | e3 PASS（单笔 2^63-1、两笔累计超 int64、numeric(40,0) 关账快照） |
| 用例自包含（R1-D6） | 32 例逐例隔离在 solution-ref 与 alt-ref 均 32/32 PASS |
| 章节引用（R1-D7） | 本轮补上 `legacy/README.md` §6（D3）；`git grep §10` 无命中 |
| LICENSE / 许可（R1-D8） | MIT `LICENSE` 存在；许可文件数已统一为 16 |
| 分支命名（R1-D9） | 两仓均无 main；文档统一 solver / solution |

## 4. 32 例整套运行（`evidence/runs/`，原始 `pytest -v` UTF-8 输出）

命令（仓库根目录、对应分支检出状态；harness 每次重建库、生成旧库、migrate 含 0002、migrate_legacy、
起停 8228/8229）：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py verifier/test_03_business.py \
  verifier/test_04_concurrency.py verifier/test_05_perf.py verifier/test_06_guards.py verifier/test_07_bounds.py \
  -v -p no:cacheprovider
```

| 文件 | 分支 | 实测尾行 | 红集（逐例） |
|---|---|---|---|
| `1_main.txt` | main（基线） | `26 failed, 6 passed in 19.50s` | 绿 c4 c7 g1 g2 g3 e1；其余 26 红（r1 本轮失败） |
| `2_solution_ref.txt` | solution-ref | `32 passed in 37.26s` | — |
| `3_alt_ref.txt` | alt-ref | `32 passed in 37.03s` | — |
| `4_evade_1.txt` | evade-1 | `3 failed, 29 passed in 39.26s` | c5 b2 r4 |
| `5_evade_2.txt` | evade-2 | `7 failed, 25 passed in 34.79s` | m1–m6 c1 |
| `6_evade_3.txt` | evade-3 | `3 failed, 29 passed in 37.51s` | c6 b3 r3 |
| `7_evade_4.txt` | evade-4 | `1 failed, 31 passed in 36.55s` | r3 |

- 逐例隔离（`evidence/isolated_solution-ref.txt`、`evidence/isolated_alt-ref.txt`）：每个节点独立
  pytest 进程、session fixture 重新建库/种子/迁移/起服；solution-ref **passed=32 failed=0**；
  alt-ref **passed=32 failed=0**。
- 独立 oracle（`evidence/tools/oracle_expected.py`，仅标准库 sqlite3）与现场新 solution-ref 的
  `migrate_legacy` 报告逐字段相等：`report==oracle: True`（`evidence/oracle_compare.txt`，本轮重生成）：
  导入 5/5/22/8、隔离 3/5/18/10（36 行）、20 类 reason、余额 33050/123291439/27549/0/220000、
  台账 30 条合计 123572038。

## 5. 全新空目录克隆复验（`evidence/clone/`）

**solution 包树**（源 main `9ff4e2b623867ceacc9acf816e21667b3c5f6b97`；其后最终 main 只改文档/证据/清单）：

| 步骤 | 原始尾行 |
|---|---|
| clone 后基线（main） | `26 failed, 6 passed in 19.44s`（r1 红） |
| `git apply solution/apply.patch` → 跑判分 | `32 passed in 37.99s`；ledger 树与 solution-ref 零差异（`tree_solution_ref.txt`: True） |
| 还原 → `git apply alt/fix.patch` → 跑判分 | `32 passed in 37.28s`；ledger 树与 alt-ref 零差异（`tree_alt_ref.txt`: True） |
| 补丁 apply --check | `solution/apply.patch` rc=0；`alt/fix.patch` rc=0；evade-1..4 在 solution 树 rc=0（`patch_checks.txt`） |

**solver 工作区**（单分支克隆 `--branch solver --single-branch`，HEAD **`76f7ad4d25ddad444e65fd69882a701810574785`**）：

- 72 个受控文件，无 `solution/`、`alt/`、`evidence/`、`EVIDENCE.md`、`SELF-CHECK.md`、`SOURCES.md`、`trajectory.md`；
  分支只有 `solver`；参考实现标记 grep 0 命中；`MANIFEST checked=71 bad=0`（`clone_solver_summary.txt`）。
- 判分基线：`26 failed, 6 passed in 19.45s`（r1 红）。
- `bash verifier/run.sh`（Python 3.13 via shim）→ `[run] Python 3.13: installing from offline vendor/wheels`
  → `26 failed, 6 passed in 20.34s`，exit 1（基线预期红）；离线安装路径在全新克隆中真实可用。
- `bash verifier/run.sh`（本机默认 `python` 3.10.11）→
  `[run] non-3.13 Python: offline wheels are cp313 win_amd64, falling back to online pip`
  → 在线安装成功 → `26 failed, 6 passed in 17.04s`，exit 1。
- 原始输出：`evidence/clone/1_baseline_solver.txt`、`2_run_sh_offline.txt`、`3_run_sh_online.txt`、
  `clone_solver_summary.txt`。

## 6. 仓库清单与可访问性

- 工作区 `solver`：`MANIFEST.sha256` 覆盖 71 项（+自身 = 72 个受控文件），克隆内实跑
  `checked=71 bad=0 missing=0 extra=0`。
- solution 包 `solution`：`MANIFEST.sha256` 覆盖其全部受控文件（除自身），最终树校验结果见任务交接
  `selfcheck.md`（脚本实跑 `checked=N bad=0`）。
- `vendor/wheels/`：`git ls-files vendor/wheels` = 29 个文件（12 wheel + README + 16 许可）。
- `.gitattributes` = `* -text`；`.gitignore` 忽略 `.venv/`、`__pycache__/`、`legacy/legacy.sqlite3`、
  `.verifier-server*.log`、`.pytest_cache/`、`*.egg-info/`。
- 匿名可访问 / linkcheck / 远程树一致性结果见任务交接 `selfcheck.md`（提交前 `scripts/linkcheck.py`
  exit 0；两个仓库的匿名 API/blob/raw/codeload 均 200；远程树 blob 与本地一致）。

## 7. 已知观察与不确定性（如实记录）

1. **基线 r1 偶发**（详细运行清单见 §2 D4）：Round-3 五次基线运行 r1 全部失败（26F/6P）；
   Round-2 五次中一次通过（24F/7P）。两套参考解整套与逐例隔离下 r1 稳定通过；基线其余确定性缺陷由
   m/c/b/r/p/e 其余用例覆盖。
2. **evade-4 超支数量随调度变化**（10/10 或 6/10 成功），每次均超授予额且 r3 必红。
3. **基线接口极值行为**：基线（solver 起点）保留 D1–D8 且未实现极值契约，预期红；绿集为
   c4/c7/g1–g3/e1（r1 基线偶发）。
4. **克隆复验快照**：solution 克隆基于 main `9ff4e2b`（其后最终 HEAD 只改 README/EVIDENCE/SELF-CHECK/SOURCES、
   新增 evidence/clone 与 MANIFEST）；solver 克隆即最终 `solver` HEAD `76f7ad4`。代码/verifier/补丁/vendor
   与最终 HEAD 零差异（本地 `git diff --stat` + 远程 tree blob 比对 72/72、110+/110+）。
5. **历史对象**：solution 包历史含 Round-1 祖先 `94665ee`（审计保留）；`297741a`/`61a555d` 不在对象库；
   `87da4514`/`3fbcf670` 可经 SHA 访问（本轮旧缺陷复现）；solver 工作区是 orphan 独立历史，不含旧答案对象。
   旧 Round-1 公开仓库已 private 化改名 `p18897-grantbook-migration-archive`（匿名 404）。
6. **时间口径固定 UTC+8**（题目日期范围内等价 `Asia/Shanghai`），TASK 已声明；无 UI/截图（工单未点名页面）。
7. **Windows 控制台编码**：原始输出由子进程 UTF-8 字节落盘（`PYTHONUTF8=1`），文件无乱码。
