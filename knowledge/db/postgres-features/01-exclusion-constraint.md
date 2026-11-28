# Exclusion Constraint（排他制約）― 「重なり」を DB が拒否する

対象: 予約・シフト・料金期間など、期間の重複を禁止したいデータを扱う開発者
ゴール: 排他制約の仕組みと書き方を理解し、アプリ側のチェックや分散ロックに頼らずに重複を防げるようになる

## 1. なぜ必要か ― SELECT してから INSERT は壊れる

よくある実装は「重なる予約が無いか SELECT で確かめ、無ければ INSERT する」。これは同時に2つのリクエストが来ると壊れる。

| 時点 | リクエスト A | リクエスト B |
| --- | --- | --- |
| ① | 10:00〜11:00 の重なりを SELECT → 0件 | |
| ② | | 10:30〜11:30 の重なりを SELECT → 0件（A はまだコミット前） |
| ③ | INSERT → コミット | |
| ④ | | INSERT → コミット（重複予約が成立） |

MVCC では B から A の未コミット行は見えないため、どちらのチェックも通ってしまう（[postgres-mvcc](../postgres-mvcc/README.md)）。防ぐには、テーブルロック・Advisory Lock・Serializable 分離レベルのどれかが必要になる。排他制約を使えば、DB がこれを制約として保証する。

## 2. UNIQUE 制約の一般化として理解する

UNIQUE 制約は「同じ値（`=`）の行が2つあってはいけない」という制約。排他制約はこの `=` を任意の演算子に一般化したもの。

```text
EXCLUDE USING <インデックス方式> (列1 WITH 演算子1, 列2 WITH 演算子2, ...)
```

「どの2行を取っても、全ての `列 演算子 列` が同時に true になってはいけない」という意味になる。

| 書き方 | 意味 |
| --- | --- |
| `EXCLUDE USING btree (email WITH =)` | UNIQUE (email) と同じ |
| `EXCLUDE USING gist (during WITH &&)` | 期間が重なる行を禁止 |
| `EXCLUDE USING gist (room_id WITH =, during WITH &&)` | 同じ部屋で、かつ期間が重なる行を禁止 |

## 3. 基本形: 会議室の重複予約を禁止する

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE reservations (
    id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INT NOT NULL,
    during  TSTZRANGE NOT NULL,
    CHECK (NOT isempty(during)),
    EXCLUDE USING GIST (
        room_id WITH =,
        during  WITH &&
    )
);
```

| 部品 | 役割 |
| --- | --- |
| `TSTZRANGE` | 開始と終了を1つの値で持つ範囲型（[Range型](./02-range-types.md)） |
| `during WITH &&` | 範囲が重なる（overlap）行同士を禁止する |
| `room_id WITH =` | 同じ部屋同士だけを比べる。部屋が違えば重なってよい |
| `USING GIST` | 排他制約はインデックスで実装される。`&&` を扱えるのは GiST（または SP-GiST） |
| `btree_gist` | 本来 B-Tree 用の `INT` の `=` を GiST で扱えるようにする拡張 |
| `CHECK (NOT isempty(during))` | 空の範囲は何とも重ならないため、すり抜けを防ぐ |

## 4. 違反したときの挙動

```sql
INSERT INTO reservations (room_id, during)
VALUES (1, '[2026-12-01 10:00+09, 2026-12-01 11:00+09)');

INSERT INTO reservations (room_id, during)
VALUES (1, '[2026-12-01 10:30+09, 2026-12-01 11:30+09)');
```

```text
ERROR:  conflicting key value violates exclusion constraint "reservations_room_id_during_excl"
DETAIL:  Key (room_id, during)=(1, ["2026-12-01 10:30:00+09","2026-12-01 11:30:00+09")) conflicts with existing key (1, ["2026-12-01 10:00:00+09","2026-12-01 11:00:00+09")).
```

- SQLSTATE は `23P01`（exclusion_violation）。アプリではこのコードを捕まえて 409 Conflict などに変換する。
- 同時に INSERT した場合、後から来た側は先のトランザクションの結末を待つ。先がコミットすればエラー、ロールバックすれば成功する。UNIQUE 制約と同じ動き。

## 5. 隣接は許可する ― 半開区間

`[10:00, 11:00)` と `[11:00, 12:00)` は重ならない。終了を含まない半開区間 `[)` を使えば、連続した予約を自然に許可できる。閉区間 `[]` で持つと、11:00 ちょうどで重なると判定されてしまう。

## 6. 応用

### キャンセル済みは対象外にする（WHERE 付き）

```sql
ALTER TABLE reservations ADD COLUMN status TEXT NOT NULL DEFAULT 'active';

ALTER TABLE reservations
    ADD CONSTRAINT no_double_booking
    EXCLUDE USING GIST (room_id WITH =, during WITH &&)
    WHERE (status <> 'cancelled');
```

> `status` が `cancelled` 以外の行同士だけで重複を禁止する。キャンセルした枠には新しい予約を入れられる。

### 「同じ部屋」ではなく「違う値」を禁止する

```sql
-- 1つの期間に、同じ車両へ別のドライバーを割り当てない
EXCLUDE USING GIST (vehicle_id WITH =, driver_id WITH <>, during WITH &&)
```

`<>` を使うと「同じドライバーなら重なってよいが、別のドライバーは禁止」のような制約も書ける。

### 遅延チェック

`DEFERRABLE INITIALLY DEFERRED` を付けると、チェックをコミット時まで遅らせられる。予約枠を入れ替える（A と B の時間を交換する）ような更新で、途中の状態が一時的に重なる場合に使う。

## 7. 注意点

| 注意 | 内容 |
| --- | --- |
| UPSERT との相性 | `ON CONFLICT DO UPDATE` の判定対象（arbiter）に排他制約は使えない。`ON CONFLICT DO NOTHING`（対象を指定しない形）は使える |
| パーティションテーブル | パーティションテーブルへの排他制約は PostgreSQL 17 から。パーティションキーを `=` で含める必要がある |
| 書き込み性能 | INSERT・UPDATE のたびに GiST インデックスを検索する。通常の UNIQUE より重い |
| 既存データ | 制約を足すときに既存データが違反していると失敗する。先に重複を洗い出す |

## 8. 他の方法との比較

| 方法 | 同時実行に強いか | コメント |
| --- | --- | --- |
| アプリで SELECT → INSERT | 弱い | 1節のとおり壊れる |
| Redis などの分散ロック | 条件付き | ロックの期限切れ・取り忘れで破れる。インフラが増える |
| Advisory Lock（部屋IDをキー） | 強い | 全ての書き込み経路がロックを取る約束が必要（[Advisory Lock](./04-advisory-lock.md)） |
| Serializable | 強い | リトライ処理が必須（[postgres-mvcc の 03](../postgres-mvcc/03-serializable.md)） |
| 排他制約 | 強い | 書き込み経路に関係なく DB が保証する |

## 参考

- [Exclusion Constraints](https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION)
- [btree_gist](https://www.postgresql.org/docs/current/btree-gist.html)
