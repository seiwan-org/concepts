# Range型（範囲型）― 開始と終了を1つの値で持つ

対象: 期間・価格帯・番号帯など、範囲を扱うテーブルを設計する開発者
ゴール: Range型の境界・演算子・関数・インデックスを理解し、2カラム方式より簡潔で安全に範囲を扱えるようになる

## 1. 2カラム方式の困りごと

`start_at` と `end_at` の2カラムで期間を持つと、次のような問題が出る。

- 重なり判定の条件 `start_at < :end AND end_at > :start` を毎回正しく書く必要がある（`<=` との取り違えが起きやすい）。
- 「終了を含むか」がスキーマから読み取れない。
- `start_at > end_at` のような壊れた値を防ぐには、別途 CHECK 制約が要る。
- 重なりの禁止を制約で書けない。

Range型なら、範囲そのものを1つの値として扱える。

## 2. 組み込みの型

| 型 | 要素の型 | 例 |
| --- | --- | --- |
| `int4range` | integer | 座席番号 1〜10 |
| `int8range` | bigint | ID の採番帯 |
| `numrange` | numeric | 価格帯 1000〜4999.99 |
| `daterange` | date | 宿泊期間 |
| `tsrange` | timestamp | タイムゾーンなしの日時範囲 |
| `tstzrange` | timestamptz | タイムゾーン付きの日時範囲（予約など、基本はこれ） |

PostgreSQL 14 からは、飛び飛びの範囲の集合を1つの値で持てる multirange 型（`tstzmultirange` など）もある。

## 3. 境界の書き方

| 表記 | 意味 |
| --- | --- |
| `[a,b]` | a 以上 b 以下 |
| `[a,b)` | a 以上 b 未満（半開区間。最もよく使う） |
| `(a,b]` | a より大きく b 以下 |
| `(a,b)` | a より大きく b 未満 |
| `[a,)` | a 以上、上限なし |
| `empty` | 空の範囲 |

```sql
SELECT '[2026-12-01, 2026-12-08)'::daterange;          -- リテラル
SELECT daterange('2026-12-01', '2026-12-08');           -- コンストラクタ（既定は '[)'）
SELECT daterange('2026-12-01', '2026-12-08', '[]');     -- 境界を指定
SELECT tstzrange(now(), NULL);                          -- 今から無期限
```

離散型（`int4range`・`int8range`・`daterange`）は、内部で `[)` 形式に正規化される。

```sql
SELECT '[1,10]'::int4range;   -- 結果: [1,11)
```

## 4. 演算子

| 演算子 | 意味 | 例（true になるもの） |
| --- | --- | --- |
| `&&` | 重なる | `'[1,5)' && '[3,8)'` |
| `@>` | 左が右を含む（範囲・要素どちらも可） | `'[1,10)' @> 5`、`'[1,10)' @> '[2,3)'` |
| `<@` | 左が右に含まれる | `5 <@ '[1,10)'` |
| `<<` | 完全に左側 | `'[1,3)' << '[5,8)'` |
| `>>` | 完全に右側 | `'[5,8)' >> '[1,3)'` |
| `-\|-` | 隣接する | `'[1,3)' -\|- '[3,5)'` |
| `+` | 和（隙間があるとエラー） | `'[1,3)' + '[3,5)'` → `[1,5)` |
| `*` | 共通部分 | `'[1,5)' * '[3,8)'` → `[3,5)` |
| `-` | 差 | `'[1,5)' - '[3,8)'` → `[1,3)` |

## 5. 関数

| 関数 | 返すもの |
| --- | --- |
| `lower(r)` / `upper(r)` | 下限・上限（無限なら NULL） |
| `lower_inc(r)` / `upper_inc(r)` | 境界を含むか |
| `lower_inf(r)` / `upper_inf(r)` | 境界が無限か |
| `isempty(r)` | 空の範囲か |
| `range_merge(r1, r2)` | 両方を覆う最小の範囲 |
| `range_agg(r)` | 集約して multirange にする（PostgreSQL 14+） |

## 6. よく使うクエリ

```sql
-- 期間と重なる予約
SELECT * FROM reservations
WHERE during && tstzrange('2026-12-01 00:00+09', '2026-12-08 00:00+09', '[)');

-- ある時刻に進行中の予約
SELECT * FROM reservations
WHERE during @> '2026-12-01 10:15+09'::timestamptz;

-- 期間を丸ごと含む予約（長期の貸し切りなど）
SELECT * FROM reservations
WHERE during @> tstzrange('2026-12-01 00:00+09', '2026-12-08 00:00+09', '[)');

-- 部屋ごとの空き時間（1日から予約済みを引く）
SELECT room_id,
       tstzmultirange(tstzrange('2026-12-01 09:00+09', '2026-12-01 18:00+09'))
       - range_agg(during) AS free
FROM reservations
WHERE during && tstzrange('2026-12-01 09:00+09', '2026-12-01 18:00+09')
GROUP BY room_id;
```

> 最後のクエリは、営業時間 9:00〜18:00 から予約済みの範囲をまとめて引き、部屋ごとの空き時間を multirange で返す。

## 7. インデックス

| 方式 | 効く演算子 |
| --- | --- |
| GiST | `&&` `@>` `<@` `<<` `>>` `-\|-` など |
| SP-GiST | GiST とほぼ同じ |
| B-Tree | `=` と並び替えのみ（重なり検索には効かない） |

```sql
CREATE INDEX idx_reservations_during ON reservations USING GIST (during);
```

GiST（Generalized Search Tree、汎用検索木）は、範囲をまとめた「外枠」を木構造で持ち、検索範囲と重ならない枝を丸ごと飛ばす。[Exclusion Constraint](./01-exclusion-constraint.md) を作ると、同じ GiST インデックスが自動で作られる。

## 8. 注意点

- タイムゾーンが絡むなら `tsrange` ではなく `tstzrange` を使う。
- 範囲型の列は ORM のサポートが弱いことがある。読み書きで `lower()` / `upper()` に分ける、ビューで2カラムに見せるなどの工夫が要る場合がある。
- 2カラム方式のまま重なり検索を速くしたいときは、式インデックス `USING GIST (tstzrange(start_at, end_at))` が使える。

## 参考

- [Range Types](https://www.postgresql.org/docs/current/rangetypes.html)
- [Range/Multirange Functions and Operators](https://www.postgresql.org/docs/current/functions-range.html)
