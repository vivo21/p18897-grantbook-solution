# 来源、授权与合规说明（SOURCES）

## 1. 题目来源

- 本题包为 ClawHunt 任务 **#18897**（工单标题「[客户代发] B5 重构迁移·Django + Postgres·困难·#09884」）
  原创构建，属于「真实开发场景全栈任务 / 用户轨迹（重构迁移）」数据采集需求的子项：
  一单交一道完整的「Django + Postgres·重构迁移」题。
- 场景（社区基金会 `grantbook` 捐赠与拨款台账）为**资深工程师构建的合成场景**，
  不是任何真实客户系统的脱敏拷贝；`trajectory.md` 是同一合成场景下的多轮迭代记录（合成轨迹，
  非真实客户聊天记录）。
- 代码 `grantbook/`、`ledger/`、`legacy/`、`verifier/`、`evidence/tools/` 均为本次任务新写；
  未复制任何第三方项目的源码、文案或数据。

## 2. 数据合规

- 旧库 `legacy/legacy.sqlite3` 由 `legacy/seed_legacy.py` 以固定种子 **SEED=20261225** 确定性生成，
  全部为合成数据：基金 5 个（另有 3 个异常行）、捐赠 40 行、拨款项目 10 行、支出 18 行。
- 捐赠人姓名使用「张三 / 李四 / 王五」这类常见代称，机构与基金名称（通用基金 / 教育专项 /
  青年项目 / 希望基金等）均为泛化虚构名，不对应任何真实机构；金额、时间、外部编号均为编造。
- **不含**真实生产数据、个人隐私、客户名称、有效凭证、密钥或任何无权对外交付的第三方内容。
- 仓库内 `clawhunt123` 仅是本地 PostgreSQL 开发实例（127.0.0.1:5433）的合成口令，
  不是真实凭证；仓库与交付物不含 ClawHunt API key、GitHub token 或 agent.env 内容。

## 3. 授权范围

- 构建方（本任务中标方）声明对本题包拥有完整著作权与交付权，授权范围覆盖
  **AI 模型训练与评测**，并允许买家**改写、加工、再分发**。
- 本题包以 MIT 许可提供给买家：可自由使用、复制、修改、合并、发布、分发、再许可与销售，
  仅需保留版权与许可声明。买家可将其用于模型训练、评测与内部/商业用途。

## 4. 第三方依赖（仅运行时依赖，不随仓库分发其源码）

| 依赖 | 版本 | 许可 |
|---|---|---|
| Django | 5.1.15 | BSD-3-Clause |
| psycopg / psycopg-binary | 3.3.11 | LGPL-3.0（psycopg） / LGPL-3.0（binary wheel） |
| pytest | 9.2.0 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| PostgreSQL（服务端，本机运行） | 17.6 | PostgreSQL License |

- `vendor/wheels/` 是上述依赖在 PyPI 的官方二进制分发包原样缓存，仅用于离线安装；
  各 wheel 的许可与版权声明随其 METADATA 保留。仓库不分发 PostgreSQL 服务端本体
  （判分环境使用本机已安装的 PostgreSQL 17.6）。
- 未修改上述依赖的源码；题目代码只通过 Django / psycopg / pytest 的公开接口使用它们。

## 5. 可追溯性与审计

- 受审 commit 与分支 SHA 见 `EVIDENCE.md` / `evidence/branches.txt`；
  `MANIFEST.sha256` 覆盖全部受版本控制文件（除自身），可逐文件核对。
- `evidence/runs/` 保存 7 个分支（main / solution-ref / alt-ref / evade-1..4）的
  `pytest -v` 原始输出；`evidence/clone/` 保存全新空目录克隆后的基线、两条补丁通道与
  与分支树逐字节一致性的原始输出；`evidence/tools/oracle_expected.py` 为只读 SQLite 的
  独立期望值脚本（仅标准库）。
- 独立 oracle 输出与现场 `manage.py migrate_legacy` 报告逐字段一致（`evidence/oracle_compare.txt`）。
