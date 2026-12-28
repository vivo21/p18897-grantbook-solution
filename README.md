【p18897 grantbook·重构迁移题】evade-4（规避样本）代码分支 / 2026-12-29

> 本分支只承载规避样本代码；完整题包文档、判分证据与分支 SHA 见 `solution` 分支。

- 在 `solution-ref` 上单点退化：去掉拨款读余额到写入之间的行锁（`ledger/services.py` 的 `create_disbursement`），并发下会超授予额。
- 预期被 verifier 判红：`r3`（并发超授予额；成功笔数随调度变化，但均超过授予额）；原始输出见 solution 分支 `evidence/runs/7_evade_4.txt`。
