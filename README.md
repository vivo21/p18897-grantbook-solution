【p18897 grantbook·重构迁移题】evade-1（规避样本）代码分支 / 2026-12-29

> 本分支只承载规避样本代码；完整题包文档、判分证据与分支 SHA 见 `solution` 分支。

- 在 `solution-ref` 上单点退化：去掉累计退款上限校验（`ledger/services.py` 的 `create_refund`）。
- 预期被 verifier 判红：`c5`、`b2`、`r4`（超额退款被接受）；原始输出见 solution 分支 `evidence/runs/4_evade_1.txt`。
