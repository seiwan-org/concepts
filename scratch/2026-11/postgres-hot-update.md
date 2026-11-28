---
author: seiwan
date: 2026-11-28
status: open
---

# PostgreSQL の HOT update

HOT 更新でまだわからないことの書き留め。わかったこと（条件・BRIN の例外・統計ビューでの確かめ方）は [postgres-mvcc の 05-hot-update](../../knowledge/db/postgres-mvcc/05-hot-update.md) に移した。

## まだわからないこと

- `n_tup_newpage_upd` が多いとき、fillfactor をどこまで下げればよいかの目安。
- 部分インデックスの WHERE 条件の列だけを変えたときに HOT にならない理由（[postgres-lock の job-queue](../../knowledge/db/postgres-lock/04-job-queue.md) に一言だけある）。
- HOT チェーンが長くなったときに読み取りがどれくらい遅くなるか。

## 出典

- PostgreSQL Documentation「Heap-Only Tuples (HOT)」 https://www.postgresql.org/docs/current/storage-hot.html
