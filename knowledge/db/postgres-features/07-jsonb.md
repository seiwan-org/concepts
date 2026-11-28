# JSONB ― 柔軟な属性を RDB に持たせる

対象: スキーマが決まりきらない属性を扱いたい開発者
ゴール: JSONB 列の検索・インデックスと、通常カラムとの使い分けを判断できる

## できること

柔軟な JSON 属性を保持しつつ、RDB のトランザクションを活用できる。

```sql
CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    name TEXT,
    attributes JSONB
);
SELECT * FROM customers
WHERE attributes @> '{"membership":"gold"}';
CREATE INDEX idx_attributes
ON customers USING GIN (attributes);
```

> JSONB列 `attributes` を持つ顧客テーブルを作成し、`membership` が `gold` の顧客を検索する。続いて `attributes` にGINインデックスを作成し、JSONBの包含検索などを高速化できるようにする。

## 使い分け

- CRM のカスタム項目などに有効。
- 頻繁に JOIN・制約・更新する主要属性は、通常のカラムも検討する。
