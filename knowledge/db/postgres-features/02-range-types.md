# Range型（範囲型）― 範囲を1つの値として扱う

対象: 期間・数値範囲を扱うテーブルを設計する開発者
ゴール: Range型と演算子を使って「重なり」「包含」を簡潔に検索できるようになる

## 型の種類

| 型 | 用途 |
| --- | --- |
| int4range | 整数 |
| numrange | 数値 |
| daterange | 日付 |
| tsrange | タイムゾーンなしの日時 |
| tstzrange | タイムゾーン付き日時 |

## 演算子

| 演算子 | 意味 |
| --- | --- |
| `&&` | 重複 |
| `@>` | 包含 |
| `-\|-` | 隣接 |
| `<<` | 完全に左側 |

## 例: 期間と重なる予約を探す

```sql
SELECT *
FROM reservations
WHERE during && tstzrange(
    '2026-12-01 00:00+09',
    '2026-12-08 00:00+09',
    '[)'
);
```

> 2026年12月1日0時から12月8日0時まで（日本時間）の範囲と重なる予約を取得する。`[)` は開始を含み、終了を含まない範囲を表す。

`@>` を使えば、検索対象期間を完全に包含する予約も取得できる。

開始・終了の2カラムだけで検索する場合は `start < 検索終了 AND end > 検索開始` が半開区間の重複条件。

## GiST インデックスで高速化する

GiST（ジスト）は PostgreSQL のインデックス方式の一つで、正式には Generalized Search Tree（汎用検索木）。`during` 列に GiST インデックスを作ると、指定した期間と重なる予約を探す `&&` 演算子の検索を高速化できる場合がある。

```sql
CREATE INDEX idx_reservations_during
ON reservations USING GIST (during);
```

インデックス方式の全体像は [インデックス方式](./05-index-types.md) を参照。Range型を使った重複禁止は [Exclusion Constraint](./01-exclusion-constraint.md)。

## 参考

- [Range Types](https://www.postgresql.org/docs/current/rangetypes.html)
