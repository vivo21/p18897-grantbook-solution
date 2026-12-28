# SELF-CHECK —— p18897 执行方自查（SOP §4 八道闸门）

任务：ClawHunt #18897「[客户代发] B5 重构迁移·Django + Postgres·困难·#09884」，中标 $92.15。
形态：public 仓库的「一道完整 Django + PostgreSQL 重构迁移题包」。结论：**题包完成并冻结，
未推交付仓库 main、未向平台提交 solution；无阻塞，等待独立审查与最终发布。**

> 本文件是仓库内的自查摘要；逐条命令与原始输出见 `EVIDENCE.md` 与 `evidence/`。

## 1. 内容与规格（§4.1）

- 工单五条 AC → `TASK.md` §8/§9 逐条映射；28 个用例按 m/c/b/r/p/g 编号，测试名即口径。
- 规格名词全部有定义并断言：余额=台账带符号合计（§3）、期间=UTC+8 自然月（§3）、
  幂等指纹（§5.2）、关账快照 5 值（§5.5）、迁移 20 类隔离原因与处理顺序（§6）、
  查询预算（§7）。
- 边界覆盖：空/坏 JSON、缺字段、0/负/字符串/小数/bool/null/超长/空白、无时区与纯日期、
  等价时区写法、跨年期间边界、重复引用同异载荷、停用基金、已结项项目、恰好等于上限与超 1 分、
  重放发生在关账/停用之后、非法分页/日期/期间、10 线程并发（含 8228/8229 跨进程）、
  20 类迁移隔离原因、重复执行迁移。
- 数据全部合成（SEED=20261225）；无真实个人信息、客户名称、凭证或生产数据。
- 文案语言：接口错误 detail 全部中文并逐条进测试断言；CSV 表头与类型标签中文（捐赠/退款/拨款）。
  本题无 UI，渲染文本扫描与截图闸门不适用。

## 2. 交付物逐项对照（§4.2）

工单【每题须含】原文 → 证据：

| # | 工单原文条目 | 证据 | 状态 |
|---|---|---|---|
| 1 | 任务说明 | `TASK.md`（11 节，含环境/模型/接口/校验/幂等/迁移/性能/判分/缺陷/边界/来源） | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | `main`：`grantbook/`+`ledger/`（半成品 D1–D8）+`legacy/`（旧 SQLite 生成器与旧单体）+`vendor/wheels/`+`requirements.txt` | 有 |
| 3 | 参考解 | `solution-ref`（`solution/apply.patch`）与 `alt-ref`（`alt/fix.patch`），机制不同，均 28/28 | 有 |
| 4 | 验收标准或 verifier | 工单 AC（`TASK.md` §8）+ 独立 verifier 28 例（`verifier/`，不 import 被测模块） | 有 |
| 5 | 来源与授权说明 | `SOURCES.md`（原创、合成数据、MIT、依赖许可、无凭证） | 有 |

反向再读：`evidence/` 每个文件指回「判分/迁移守恒/来源追溯」之一；`trajectory.md` 是合成
多轮迭代轨迹；无无关素材。

## 3. 证据覆盖（§4.3）

- 后端题、无界面与可点控件，截图类证据不适用（`TASK.md` §11 声明）。
- 每个接口状态由 c/b/r/p 用例程序化覆盖；有状态主张都配断言（pytest exit 1 即红）；
  七分支原始输出落盘 `evidence/runs/`；克隆复验落盘 `evidence/clone/`。

## 4. 测试有效性（§4.4 反向验证）

- 缺陷塞回参考解：evade-1 去退款上限 → c5/c7/b2/b5/r4 红；
  evade-2 迁移不查 state → m1–m6/c1/c5 红；
  evade-3 去拨款剩余额度 → c6/b3/r3 红；
  evade-4 去拨款行锁 → r3 红（并发 6/10 或 10/10 成功，均超 5000 授予额）。
- 字面期望值独立：`evidence/tools/oracle_expected.py`（仅标准库 sqlite3）按 TASK 规则重算，
  与现场迁移报告逐字段相等（`report==oracle: True`），verifier 内期望以字面量写死（22/8/18/10、
  余额 33050/123291439/27549/0/220000、36 条隔离、30 条台账、合计 123572038）。
- 判分器不 import 被测模块（只 HTTP + psycopg 直查 + manage.py 子进程）；PG 原始行与 HTTP 双侧比对；
  两套机制不同的实现均 28/28。
- 基线（未修）红 23–24 条（r1 为并发用例偶发），详见 `EVIDENCE.md` §2/§8。

## 5. 真实输入验证（§4.5）

- 旧库真实规模：funds 8 / donations 40 / grants 10 / payouts 18（含脏金额文本、无时区时间、
  重复引用、void/draft、停用基金、已结项拨款、累计超授予额、时区偏移、跨年期间边界）。
- 独立 oracle 与判分期望一致；旧实现（基线）vs 新实现差异：基线 23F/5P → 参考解 28P。
- 真实并发：10 线程 HTTP（8228/8229 跨进程）+ PostgreSQL 多连接，参考解 r1–r5 全绿。

## 6. 仓库与可访问性（§4.6）

- `.gitattributes` = `* -text`（防换行转换改哈希）；`.venv`、`legacy/legacy.sqlite3`、
  `.verifier-server*.log`、`__pycache__` 均被 `.gitignore` 忽略；`git status` 干净。
- `MANIFEST.sha256` 覆盖除自身外的全部受版本控制文件；最终树校验结果见任务交接 `selfcheck.md`
  （脚本实跑 `checked=N bad=0`）。
- 全新空目录克隆：基线（24F/4P）→ `git apply solution/apply.patch` → 28P → 还原 →
  `git apply alt/fix.patch` → 28P；补丁树零差异；规避补丁 apply --check 全 0（`evidence/clone/`）。
- 匿名可访问与 linkcheck 结果在任务交接 `selfcheck.md` 中记录（提交前对 delivery.json 跑
  `scripts/linkcheck.py`，要求 exit 0）。
- 证据文件全部在仓库内；无网盘/登录/提取码/只列文件名；5433、8228/8229 是题面声明的本地判分环境。

## 7. 自述一致性（§4.7）

- `README.md` 的分支表（基线 23F/5P、28P、28P、5F、8F、3F、1F）与 `evidence/runs/` 最新原始输出一致；
  分支完整 SHA 当场 `git rev-parse` 回读后写入 README/`EVIDENCE.md`/`evidence/branches.txt`。
- 版本 `evidence/versions.txt`：Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、
  tzdata 2026.6、PostgreSQL 17.6（win x64）。
- 迁移数字（40/8/10/18 源；22/8/5/5 导入；36 隔离；20 类 reason；
  余额 33050/123291439/27549/0/220000；30 条台账、合计 123572038）与 oracle 一致。
- 已知差异如实写：见 `EVIDENCE.md` §8（基线 r1 偶发、evade-4 超支数量随调度 6 或 10）。

## 8. 经济动作（§4.8）

- 交付形态：public GitHub 仓库（代码题包）；最终发布由工作台宿主/最终发布 Agent 执行
  `chlib.submit_solution`（内置 linkcheck 门禁）；本执行会话未调用任何改变订单状态的 API。
- 订单：$92.15（9215 分）/ 参考价 9700 分、escrow funded、hand_in_window_hours=72、
  `assignment_deadline=2026-12-31T12:27:31.480324Z`、max_rework_rounds=3、
  delivery_channel=platform_only、repo_visibility=public。
- 净收益记录：平台费 25% → 约 $69.11；验收通过后 96h 内去管理页「分享订单」费率降到 10%
  → 约 $82.94（**验收后提醒用户操作**）。知识包不在执行会话自动提交范围（SOP §4.10 留给放行后流程）。
