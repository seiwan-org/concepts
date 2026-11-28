# Exclusion Constraint（排他制約）― 重複予約を DB で拒否する

対象: PostgreSQL で予約・期間データを扱う開発者
ゴール: 排他制約で「同じ会議室の時間帯重複」を DB 制約として禁止できるようになる

## できること

会議室予約で、同一会議室の時間帯重複を DB 制約として禁止できる。事前 SELECT だけでは同時 INSERT による競合を防げないが、排他制約なら DB が競合する書き込みを拒否する。

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE reservations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INT NOT NULL,
    during TSTZRANGE NOT NULL,
    CHECK (NOT isempty(during)),
    EXCLUDE USING GIST (
        room_id WITH =,
        during WITH &&
    )
);
```

> `btree_gist` を有効にし、会議室IDと予約時間帯を持つテーブルを作成する。空の時間帯を禁止し、同じ `room_id` で `during` が重なる予約を排他制約で拒否する。

## 違反したとき

同じ会議室への重複予約はエラー（SQLSTATE 23P01）となる。API では 409 Conflict などに変換する。

## ポイント

- 終了を含まない半開区間 \[start, end) を使えば、隣接する予約は許可できる。範囲の書き方は [Range型](./02-range-types.md) を参照。
- 二重予約防止のためだけの Redis 分散ロックは不要になる。
