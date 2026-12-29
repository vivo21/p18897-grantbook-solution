【p18897 [客户代发] B5 重构迁移·Django + Postgres·困难·#09884】solution package / 2026-12-30（v4）

# grantbook —— 社区基金会捐赠与拨款台账（重构迁移题）· solution / 判分包

> **这是 solution 包（买家/审核方专用），不是做题者工作区。**
> 做题者只拿到干净的初始工作区仓库 `vivo21/p18897-grantbook-migration`（默认分支 `solver`）：
> 该仓库不含参考解、补丁、规避样本、判分运行输出或答案分支。本仓库（`vivo21/p18897-grantbook-solution`，
> 默认分支 `solution`）保存本题包的参考解、判分证据与全部文档，用于买家验收与独立审查。

一道「重构迁移」方向的全栈后端题：旧 SQLite Django 胖子单体 → Django 5.1 + PostgreSQL 17.6 分层实现 +
旧库数据清洗迁移 + 并发/幂等/查询预算 + 合法极值输入（CSV 日期、金额/页号上界、bigint 上限累计、
API 时间戳可表示范围）。全部数据为合成（SEED=20261225），代码原创，MIT 许可见 `LICENSE`
（授权覆盖 AI 模型训练与评测并允许改写加工）。

## 仓库与分支（v4 复测快照）

| 分支 | 内容 | commit |
|---|---|---|
| `solution`（本仓默认，= 完整题包 + 文档/证据/补丁） | 交付快照；v4 最终 commit SHA 见远程 `solution` HEAD（本轮回复给出） | 在 Round-3 基线上新增 v4：跨平台四位年份输出 + e4 CSV 断言 + Linux CI + BID-TRACE |
| `solution-ref` | 参考解 A：`select_for_update` 行锁 + 唯一约束兜底 + numeric 聚合（Python int）+ 时间可表示范围校验 | `d37d7a58abcbb0b076bd1b5635cab46b7da97d4e` |
| `alt-ref` | 参考解 B：`pg_advisory_xact_lock` 事务级咨询锁 + ORM 聚合 + Python 汇总 + 同一份 util | `2f9fffe5b46d480906ced329ff3cb8054d668bbd` |
| `evade-1` | 规避：去掉累计退款上限校验 | `91abcb5621d6d5c45c804c6f600e9725e9364c28` |
| `evade-2` | 规避：迁移不检查 `state=posted`（void/draft 也入账） | `2fe36db54abc4d3e56dbefce547c748287eb8480` |
| `evade-3` | 规避：去掉拨款剩余额度校验 | `ff036e7b067f1810637500b01ceb0cf065aa8983` |
| `evade-4` | 规避：去掉拨款读余额到写入之间的行锁（并发超支） | `da6e9d30599b5d15d43e5deb1f8ffcafad28e5b5` |

做题者工作区仓库 `vivo21/p18897-grantbook-migration`：默认分支 `solver`，v4 HEAD
`460884960015799d113c8174cf12798c58b5564e`（72 个受控文件 = 71 清单项 + MANIFEST；不含任何答案文件/分支）。

- `solution-ref` / `alt-ref` / `evade-*` 的顶层 `README.md` 是**代码分支短说明**（不再携带旧轮 28 例/旧 SHA 文本）；
  完整题包文档在本仓 `solution` 分支。
- `solution/apply.patch`（`solution` → solution-ref）与 `alt/fix.patch`（→ alt-ref）只触及
  `ledger/views.py`、`ledger/services.py`、`ledger/importer.py`；在干净树上 `git apply --check` 均为 0，
  应用后 `ledger/` 树与对应分支逐字节一致。规避补丁在 `evidence/evasion/evade-{1,2,3,4}.patch`。
- 初始 workspace：`solver` / 本仓 `solution` 的 `grantbook/` + `ledger/` 半成品（D1–D8，见 `TASK.md` §9）+
  `legacy/`（旧 SQLite 生成器 + 旧单体）+ `verifier/`（7 文件 **32 例**）+ `vendor/wheels/`
  （12 个 cp313 win_amd64 离线 wheel + `vendor/wheels/licenses/` **16 个许可文件** + README）+ `LICENSE`。

## 环境（实测）

| 组件 | 版本 |
|---|---|
| Python | 3.13.14（`.venv`；`vendor/wheels` 为 cp313 win_amd64 离线 wheel） |
| Django | 5.1.15 |
| psycopg | 3.3.11（psycopg[binary]） |
| pytest | 9.2.0 |
| tzdata | 2026.6 |
| PostgreSQL | 17.6 @ `127.0.0.1:5433`（库 `grantbook`；本地开发口令 `clawhunt123`，非真实凭证） |
| Linux CI（v4） | ubuntu-24.04 x86_64；Python 3.12.16；postgres:17.6（GitHub Actions 工作流 `.github/workflows/linux-verify.yml`） |

- Python 3.13.x 全新克隆可完全离线安装（`pip install --no-index --find-links vendor/wheels -r requirements.txt`，
  实测 rc=0）；其它 Python 版本（本机 `python` 为 3.10.11）由 `verifier/run.sh` 回退在线 pip。
- 唯一服务依赖：PostgreSQL 17.6 在 5433；不需要 Redis、消息队列或前端（无 UI/截图，工单未点名页面）。
- v4 起在 Linux（Python 3.12.16 / PostgreSQL 17.6）复测两套参考解：workflow run
  https://github.com/vivo21/p18897-grantbook-solution/actions/runs/52587002616 ，两套解均 32 passed；
  原始日志与摘要在 `evidence/linux-ci/`。

## 判分（32 例）

- 入口：`verifier/run.sh`（bash；无可用 `.venv` 时自动建环境并安装依赖；3.13 走离线 wheels，其余版本在线回退）。
- 或直接用已有虚拟环境：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py \
  verifier/test_03_business.py verifier/test_04_concurrency.py \
  verifier/test_05_perf.py verifier/test_06_guards.py verifier/test_07_bounds.py \
  -v -p no:cacheprovider
```

- `verifier/harness.py` 每个 pytest 会话自动：重建 `grantbook` 库 → 生成旧 SQLite → `migrate`（含 `0002`）→
  `migrate_legacy` → 起 8228（并发用例再起 8229）→ 跑 7 文件 32 例 → 停服；
  **每个用例都可以单独运行**（session fixture 每次重建库与迁移）。

v4 七分支整套实测（`evidence/runs-v4/`，Windows 11 / Python 3.13.14 / PostgreSQL 17.6；原始 `pytest -v` 输出）：

| 分支 | commit | 实测尾行 | 红集 |
|---|---|---|---|
| `solution` / main（基线） | `037e4640…` | `26 failed, 6 passed in 13.68s` | 绿 c4 c7 g1 g2 g3 e1；其余 26 红 |
| `solution-ref` | `d37d7a58…` | `32 passed in 24.59s` | — |
| `alt-ref` | `2f9fffe5…` | `32 passed in 24.95s` | — |
| `evade-1` | `91abcb56…` | `3 failed, 29 passed in 24.05s` | c5 b2 r4 |
| `evade-2` | `2fe36db5…` | `7 failed, 25 passed in 22.29s` | m1–m6 c1 |
| `evade-3` | `ff036e7b…` | `3 failed, 29 passed in 25.53s` | c6 b3 r3 |
| `evade-4` | `da6e9d30…` | `1 failed, 31 passed in 25.96s` | r3（并发超授予额） |

- **Linux CI 复测（v4，买家同环境）**：Python 3.12.16 + PostgreSQL 17.6（Debian）+ Django 5.1.15 +
  psycopg 3.3.11 + pytest 9.2.0；`year_format_check: 7/7 OK`；`solution-ref`（d37d7a5）`32 passed in 7.51s`，
  `alt-ref`（2f9fffe）`32 passed in 7.44s`。原始日志：`evidence/linux-ci/solution-ref.log`、`alt-ref.log`。
- 全新克隆复验（v4，`evidence/clone-v4/`）：solution 包树基线 26F/6P → `git apply solution/apply.patch`
  → 32 passed → 还原 → `git apply alt/fix.patch` → 32 passed；应用后 `ledger/` 与对应分支逐字节一致。
- 历史（v3，保留不删）：`evidence/runs/`、`evidence/isolated_*.txt`、`evidence/clone/` 是 Round-3 的
  Windows 3.13.14 运行记录（32 例同集合，v4 只在 util 年份格式化与 e4 尾断言上有差异）。
- 独立 oracle 与现场迁移报告 `report==oracle: True`（v3 运行，`evidence/oracle_compare.txt`；v4 未改
  importer/oracle，迁移用例 m1–m5 在 v4 两套解中 PASSED）。

## v4 修复摘要（订单消息 #6182）

1. **Linux/glibc 年份补零差异**：旧 `ledger/util.py` 用 `strftime("%Y-%m-%dT%H:%M:%S")` 与
   `strftime("%Y-%m")`；Linux/glibc 的 `%Y` 对年 < 1000 不补零，导致 API 返回
   `1-01-01T00:00:00Z`、期间写成 `1-01`，e4 在 Linux 上失败（Windows 不失败，所以 v1 的
   Windows 运行是 32/32）。v4 改为显式 `"%04d-%02d-..."` 格式化：`iso_z` / `local_period`
   新增 `local_date_str`，`ledger/views.py` 的 CSV「发生日期」改用同一函数；全路径不再使用
   `strftime("%Y")` 输出年份。
2. **契约与回归**：`TASK.md` §3/§4 明确年份固定四位、跨平台（`0001-01-01T00:00:00Z` 不是
   `1-01-01T00:00:00Z`）；`verifier/test_07_bounds.py` 的 e4 在年 1 边界后追加 CSV 日期
   `0001-01-01` 四位断言（用例仍 32 例）；新增 `evidence/tools/year_format_check.py`（7 组
   年 1 / 31 / 999 / 1000 / 9999 自检）。
3. **两套解复测**：Windows 3.13.14 + PG 17.6：solution-ref `32 passed in 24.59s`、alt-ref
   `32 passed in 24.95s`；Linux CI（Python 3.12.16 + PostgreSQL 17.6 Debian）：solution-ref
   `32 passed in 7.51s`、alt-ref `32 passed in 7.44s`；e4 均 PASSED。原始输出
   `evidence/runs-v4/`、`evidence/linux-ci/`；工作流 `.github/workflows/linux-verify.yml`。
4. **补丁**：`solution/apply.patch` 与 `alt/fix.patch` 由 v4 树重新生成；全新匿名克隆
   `evidence/clone-v4/`：基线 26F/6P → solution 补丁 32 passed（29.41s）→ alt 补丁 32 passed
   （26.94s），应用后 `ledger/` 与对应分支零差异。
5. **签约材料对照（如实记录，不是“已确认调整”）**：见 `BID-TRACE.md` 与
   `evidence/bid/four_items_check.txt`。签约材料 bid 109995 承诺的是 roombook 33 例 /
   done=25 / 并发成功 1 / 查询≤4；当前包是 GrantBook 32 例，仅“并发成功 1”与“捐赠列表 ≤4”
   有同形/部分对应，33 例与 done=25 无对应；平台订单线程、消息、工作间与本仓历史均无
   roombook→GrantBook 的确认调整记录。本轮只按 #6182 修 GrantBook 年份输出并说明四项，
   未按 roombook 重做题包。

## v3 修复摘要（独立审查第 2 轮 D1–D5）

1. **许可文件数**：实际为 **16**（`git ls-files vendor/wheels` = 12 wheel + README + 16 许可 = 29），
   README/EVIDENCE/SELF-CHECK/TASK/任务交接/delivery 正文统一改为 16。
2. **API 时间戳极值**：`ledger/util.py` 的 `parse_iso_tz` 校验「换算为 UTC 与 UTC+8 会计期间都在年 1..9999」，
   `parse_legacy_timestamp` 捕获越界；越界 API 时间 → 422 `<字段> 必须是包含时区的 ISO8601 时间`（不落库、不 500）；
   新增 `e4` 用例（verify 32 例）；TASK §5.1/§10 写明范围与可接受/拒绝示例。
   旧 Round-2 参考提交上的 500 复现见 `evidence/old_probe_r3.txt`。
3. **legacy/README.md** 迁移规则引用改为 `TASK.md` §6（两仓同步）。
4. **EVIDENCE 历史与 r1 运行次数**：如实写明 solution 包历史含 Round-1 祖先 `94665ee`、工作区为 orphan 独立历史；
   Round-2 基线 5 次运行 1 过 4 败、Round-3 5 次运行 0 过 5 败（与 `evidence/` 原始文件一致）。
5. **参考分支 README**：`solution-ref`/`alt-ref`/`evade-1..4` 改为代码分支短说明，删除旧 28 例/旧 SHA/`::bigint` 文本。

## 目录

```
TASK.md                    做题者契约（11 节；v4 含四位年份输出、API 时间戳可表示范围与 32 例判分表）
README.md                  本文件（solution 包说明）
BID-TRACE.md               签约材料 bid 109995 四项与当前包的对应、证据与“无确认调整记录”核查
EVIDENCE.md                验证记录（v4 复测、Round-3 历史、旧实现复现、32 例结果、克隆、版本、SHA）
SELF-CHECK.md              执行方八道闸门自查（SOP §4）
SOURCES.md                 来源、授权、依赖许可与仓库分离说明
trajectory.md              合成「重构迁移」用户轨迹
LICENSE                    MIT 全文
MANIFEST.sha256            本仓受控文件哈希清单（除自身）
manage.py / grantbook/ / ledger/   目标项目（基线为半成品）
legacy/                    旧 SQLite 生成器 + 旧单体（只读对照）
verifier/                  判分器：run.sh / harness.py / conftest.py / 7 个测试文件（32 例）
solution/apply.patch       参考解 A 补丁
alt/fix.patch              参考解 B 补丁
evidence/runs/             七分支 32 例 pytest 原始输出
evidence/runs-v4/          v4 七分支 32 例 pytest 原始输出（Windows 3.13.14）
evidence/linux-ci/         v4 Linux Python 3.12.16 + PostgreSQL 17.6 CI 原始日志与摘要
evidence/bid/              四项对应的原始命令输出
evidence/clone-v4/         v4 全新匿名克隆 + 两补丁复验原始输出
evidence/versions-v4.txt   v4 本机与 CI 版本、year_format_check 输出
evidence/isolated_*.txt    两套参考解 32 例逐例隔离运行原始输出
evidence/clone/            全新克隆复验（solution 树 + solver 工作区、离线/在线 run.sh）
evidence/evasion/          四个规避样本补丁
evidence/tools/oracle_expected.py   独立 oracle（仅标准库 sqlite3）
evidence/tools/year_format_check.py 跨平台四位年份输出自检（无数据库）
.github/workflows/linux-verify.yml  Linux Python 3.12 + PostgreSQL 17.6 两套解 CI 复测
evidence/oracle_expected.txt / oracle_compare.txt / versions.txt / seed.json / branches.txt
evidence/old_probe.txt / old_isolated.txt    Round-1 旧实现的 D3/D4/D5/D6 复现
evidence/old_probe_r3.txt                   Round-2 旧参考解的 API 时间极值 500 复现
vendor/wheels/             12 个离线 wheel（cp313 win_amd64）+ licenses/（16 个许可文件）+ README.md
requirements.txt           依赖四项（Django 5.1.15 / psycopg[binary] 3.3.11 / tzdata 2026.6 / pytest 9.2.0）
```

## 参考解要点

- `solution-ref`：写操作先 `Fund.objects.select_for_update()` 锁基金行，与关账（锁全部基金行）串行化；
  捐赠/退款/拨款先查重 → 落库 → 唯一约束 IntegrityError 兜底回读；余额用 PostgreSQL `SUM(...)` 保持
  `numeric` 后 `int()`（累计可超 int64）；关账快照列 `numeric(40,0)`；CSV 日期边界用
  `ledger/util.py` 的 `local_day_start_utc` / `local_day_end_utc` 无溢出计算；API 时间用
  `parse_iso_tz` 的 UTC / UTC+8 可表示范围校验。
- `alt-ref`：`pg_advisory_xact_lock(hashtext(...))` 对幂等键、基金、拨款项目、会计期间分层加锁；
  余额/累计/关账全部用 ORM 聚合 + Python `int` 汇总；外部契约与 `solution-ref` 完全一致。
  两套机制不同而 32 例结果一致（v4 在 Windows 与 Linux 整套均通过；v3 单例隔离记录见
  `evidence/isolated_*.txt`），证明 verifier 判的是外部行为而非某一种实现。

## 已知取舍

1. 无 UI/截图：本题为 Django + PostgreSQL 后端与数据迁移题（工单未点名页面）；接口每个状态由 32 例覆盖。
2. 时间口径固定 UTC+8（题目日期范围内与 `Asia/Shanghai` 等价、无夏令时）；API 时间戳可表示范围为年 1..9999
   （UTC 与 UTC+8 会计期间都必须可表示），越界 422 JSON，TASK 已声明。
3. 判分库名固定 `grantbook`、端口 8228/8229；并发用例起第二个 runserver 验证跨进程幂等。
4. 基线（solver 起点）保留 D1–D8 且未实现极值契约，预期红；参考解与 second implementation 32/32。
5. 基线 r1（并发）偶发红绿属基线无并发控制；两套参考解稳定绿。
6. 工作区与 solution 包物理分离：做题者只拿到工作区仓库，本仓不随题目下发。
7. **签约材料与当前包的偏离（v4 如实记录）**：bid 109995 承诺 roombook 33 例、done=25 等；
   当前 GrantBook 包 32 例。没有确认调整记录，见 `BID-TRACE.md`。本轮按 #6182 只修 GrantBook
   的年份输出并说明四项，不把四项写成已兑现/已调整。
