【p18897 grantbook·重构迁移题】evade-3（规避样本）代码分支 / 2026-12-29

> 本分支只承载规避样本代码；完整题包文档、判分证据与分支 SHA 见 `solution` 分支。

- 在 `solution-ref` 上单点退化：去掉拨款剩余额度校验（`ledger/services.py` 的 `create_disbursement`），超授予额支出直接入账。
- 预期被 verifier 判红：`c6`、`b3`、`r3`；原始输出见 solution 分支 `evidence/runs/6_evade_3.txt`。
