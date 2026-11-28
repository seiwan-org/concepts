# 定義済みロールと所有者 ― SUPERUSER を渡さずに任せる

対象: アプリ開発者〜DB 運用の初心者
ゴール: 監視・バックアップ・メンテナンスなどの作業を、SUPERUSER ではなく必要な定義済みロールだけで任せられるようになる

---

## 1. 定義済みロールとは

PostgreSQL には、最初から用意された `pg_` で始まるロールがあります。SUPERUSER でしかできなかった操作の一部を **切り出して配る** ためのものです。使い方は普通のロールと同じで、`GRANT` でメンバーにします。

```sql
GRANT pg_monitor TO monitoring;
```

出典: <https://www.postgresql.org/docs/current/predefined-roles.html>

---

## 2. 主な定義済みロール

| ロール | 許すこと | 追加された版 |
| --- | --- | --- |
| `pg_read_all_data` | 全テーブル・ビュー・シーケンスを `SELECT` できる（全スキーマの `USAGE` 込み） | 14 |
| `pg_write_all_data` | 全テーブルに `INSERT`・`UPDATE`・`DELETE` できる | 14 |
| `pg_database_owner` | 「そのDBの所有者」を表す特殊ロール（下記） | 14 |
| `pg_monitor` | 監視用。下の3つをまとめたもの | 10 |
| `pg_read_all_settings` | すべての設定値を読める | 10 |
| `pg_read_all_stats` | すべての `pg_stat_*` ビューを読める（他人のクエリ文字列も見える） | 10 |
| `pg_stat_scan_tables` | テーブルをスキャンする監視関数（`pgrowlocks` など）を使える | 10 |
| `pg_signal_backend` | 他のセッションのクエリをキャンセル・切断できる（SUPERUSER のセッションは除く） | 9.6 |
| `pg_checkpoint` | `CHECKPOINT` を実行できる | 15 |
| `pg_maintain` | 全テーブルに `VACUUM`・`ANALYZE`・`REINDEX`・`REFRESH MATERIALIZED VIEW`・`LOCK TABLE` などができる | 17 |
| `pg_use_reserved_connections` | `reserved_connections` で予約した接続枠を使える | 16 |
| `pg_create_subscription` | `CREATE SUBSCRIPTION` できる（DB の `CREATE` 権限も要る） | 16 |
| `pg_signal_autovacuum_worker` | autovacuum ワーカーをキャンセル・終了できる | 18 |
| `pg_read_server_files` | サーバー上のファイルを `COPY FROM` などで読める | 11 |
| `pg_write_server_files` | サーバー上にファイルを `COPY TO` などで書ける | 11 |
| `pg_execute_server_program` | サーバー上でプログラムを実行できる（`COPY ... PROGRAM`） | 11 |

### 危険度で分けて考える

- **最後の3つ（`pg_*_server_*`）は実質 SUPERUSER と同等** です。OS ユーザー `postgres` の権限でファイルやコマンドを扱えるので、そこから SUPERUSER に昇格できます。気軽に配らない。
- `pg_read_all_data` / `pg_write_all_data` は **RLS を飛ばしません**。RLS も無視させたいなら別途 `BYPASSRLS` 属性が要ります。
- `pg_read_all_stats` は他人の実行中クエリ（パラメータ入りの SQL を含む）が見えます。監視ツール用と割り切って配ります。

### 用途別の例

| 任せたい作業 | 渡すもの |
| --- | --- |
| 監視ツール（Prometheus exporter 等） | `pg_monitor` |
| 論理バックアップ（`pg_dump`） | `pg_read_all_data`（RLS があるなら `BYPASSRLS` も） |
| BI・分析用の読み取り専用ユーザー | 本当に全部見せてよいなら `pg_read_all_data`。そうでなければスキーマごとに `GRANT`（[05](./05-design-practice.md)） |
| メンテナンスジョブ（VACUUM・REINDEX） | `pg_maintain`（PG17〜）。それ以前はテーブルの所有者が必要 |
| 暴走クエリを止める当番 | `pg_signal_backend` |

---

## 3. pg_database_owner

`pg_database_owner` は特殊で、**そのとき接続しているデータベースの所有者だけが暗黙のメンバー** になります。誰かを明示的にメンバーにすることはできません。

PG15 からは各データベースの `public` スキーマの所有者がこのロールになりました。「DB の所有者 = public スキーマの管理者」になり、`ALTER DATABASE ... OWNER TO` で所有者を変えれば public の管理者も一緒に変わります。テンプレート DB で `pg_database_owner` に権限を付けておくと、そこから作るすべての DB で「そのDBの所有者」にその権限が付きます。

---

## 4. 所有者ロールを分ける

[02](./02-grant-objects.md#4-所有者--grant-の外側にいる人) で見たように、`DROP`・`ALTER` は所有者にしかできず、`GRANT` で渡せません。ここから、実務では次のように **所有者専用のロール** を作るのが定石です。

- テーブルを所有するのは `LOGIN` しないロール（例: `app_owner`）
- マイグレーション担当のログインロールは `app_owner` に `SET TRUE` でメンバーになり、DDL のときだけ `SET ROLE app_owner` する
- アプリが接続するロールは所有者にしない（アプリから `DROP TABLE` できないようにする）

こうしておくと、担当者が抜けてもテーブルの所有者は変わらず、`REASSIGN OWNED` で付け替える手間も起きません。具体的な SQL は [05](./05-design-practice.md) にまとめます。

次は、ここまでの道具を組み合わせた **実践的なロール設計** と、困ったときの調べ方を見ます → [05 実践: ロール設計・確認 SQL・よくある事故](./05-design-practice.md)
