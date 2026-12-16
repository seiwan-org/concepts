---
authors: [seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# Postgres の権限管理

PostgreSQL のロール・オブジェクト権限・ロールのメンバーシップ（`ADMIN` / `INHERIT` / `SET` オプション）を基礎から学び、アプリ用のロール設計と権限の確かめ方まで扱う。PostgreSQL 16 以降を前提にし、15 以前との違いは都度書く。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [ロールとロール属性](./01-roles-basics.md) | ユーザーとグループはどちらも「ロール」。`SUPERUSER`・`CREATEROLE`・`LOGIN` などの属性 |
| 02 | [オブジェクト権限と GRANT](./02-grant-objects.md) | テーブル・スキーマ・DB の権限、`PUBLIC`、所有者、`ALTER DEFAULT PRIVILEGES` |
| 03 | [ロールのメンバーシップと ADMIN OPTION](./03-membership-admin.md) | `ADMIN`・`INHERIT`・`SET` の3つのオプションと、PG16 の `CREATEROLE` の変更 |
| 04 | [定義済みロールと所有者](./04-predefined-roles.md) | `pg_read_all_data`・`pg_maintain` など、SUPERUSER を渡さずに済ませる道具 |
| 05 | [実践: ロール設計・確認 SQL・よくある事故](./05-design-practice.md) | アプリ用ロールの組み方と、権限が効かない・消せないときの調べ方 |
