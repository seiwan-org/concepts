# Row Level Security（RLS）― 行単位でアクセスを制御する

対象: マルチテナントのデータを1つのテーブルに持つ開発者
ゴール: RLS でテナント分離を DB 側に任せる方法と、その落とし穴を説明できる

## できること

```sql
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON customers
USING (
    tenant_id = current_setting('app.tenant_id')::int
);
```

> `customers` で行レベルセキュリティを有効にし、行の `tenant_id` が接続に設定された `app.tenant_id` と一致する場合にアクセスを許可するポリシーを作成する。`::int` は設定値を整数に変換する。

※ `tenant_id` 列を持つマルチテナント向けスキーマを想定（[JSONB](./07-jsonb.md) の例の `customers` とは別）。

適切なポリシーによって、アプリ側がテナント条件を忘れても他テナントの行へのアクセスを防げる。

## 注意

- テナントIDは信頼できる経路で設定する。
- 接続プール利用時に、前の利用者の設定が残って漏洩しないようにする。
- テーブル所有者や `BYPASSRLS` を持つロールはポリシーをバイパスする。

ロールと権限の基本は [postgres-privileges](../postgres-privileges/README.md) を参照。

## 参考

- [Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
