# インデックス方式 ― B-Tree / Hash / GiST / SP-GiST / GIN / BRIN

対象: B-Tree 以外のインデックスを使い分けたい開発者
ゴール: 各方式の内部構造・効く演算子・弱点を知り、クエリとデータに合う方式を選べる

インデックスの基本的な仕組み（なぜ速くなるか・カバリングなど）は [index](../../fundamentals/index/README.md) を参照。この章は PostgreSQL が持つ方式の使い分けに絞る。

## 1. 早見表

| 方式 | 構造 | 主な用途 | 効く演算子の例 |
| --- | --- | --- | --- |
| B-Tree | 平衡木（並び順を保持） | 等価・範囲・ソート・UNIQUE | `=` `<` `>` `BETWEEN` `IN` `IS NULL` |
| Hash | ハッシュ表 | 等価のみ | `=` |
| GiST | 平衡木（外枠で要約） | 範囲型・地理空間・近傍検索・排他制約 | `&&` `@>` `<->` |
| SP-GiST | 非平衡の空間分割木 | 点・IP アドレス・前方一致 | `<<` `>>` `^@` |
| GIN | 転置インデックス | JSONB・配列・全文検索・部分一致 | `@>` `?` `&&` `@@` |
| BRIN | ブロック範囲ごとの要約 | 巨大な追記型テーブル（ログ・時系列） | `=` `<` `>` |

## 2. B-Tree ― 迷ったらこれ

- `CREATE INDEX` で方式を書かなければ B-Tree になる。UNIQUE 制約・主キーも B-Tree。
- 複合インデックス `(a, b)` は「a で絞る」「a で絞って b で並べる」に効く。b だけの検索には基本的に効かない。
- `LIKE 'abc%'`（前方一致）は、照合順序が C のときか `text_pattern_ops` を付けたときに効く。`LIKE '%abc'` には効かない。
- `INCLUDE (列)` で検索に使わない列も持たせ、テーブル本体を読まずに済ませられる（PostgreSQL 11+）。
- 同じ値が多い列は重複排除で小さく保たれる（PostgreSQL 13+）。

```sql
CREATE INDEX idx_orders_user_created ON orders (user_id, created_at DESC) INCLUDE (amount);
```

## 3. Hash ― 等価検索だけ

- `=` にしか使えない。範囲検索・ソート・UNIQUE・複合インデックスには使えない。
- 長い文字列（URL など）の等価検索で、B-Tree より小さくなることがある。
- PostgreSQL 10 より前はクラッシュ時に安全でなかった。古い記事の「使うな」はこの時代の話。
- 実際には B-Tree で十分なことが多い。

## 4. GiST ― 「重なり」「近さ」の木

- 子ノードの範囲を包む外枠（バウンディングボックス）を親が持つ平衡木。検索範囲と外枠が重ならない枝を丸ごと飛ばす。
- 外枠で大まかに絞るため「候補」が返り、本当に条件を満たすかは行を見て再確認する（lossy）。
- 範囲型（[Range型](./02-range-types.md)）、PostGIS の地理空間、`pg_trgm` の類似検索に使う。
- `ORDER BY 位置 <-> 点 LIMIT 10` のような近傍検索（KNN）をインデックスで処理できる。
- [Exclusion Constraint](./01-exclusion-constraint.md) の実装に使われる。

## 5. SP-GiST ― 空間を分割する木

- 四分木・k-d 木・基数木（radix tree）のように、空間を重ならない領域に分割していく。木は平衡でなくてよい。
- 点データ、IP アドレス（`inet`）、文字列の前方一致（`^@`）などで GiST より速いことがある。
- 範囲型にも使える。

## 6. GIN ― 「この要素を含む行はどれか」の転置インデックス

- 値を要素（キー・単語・配列要素）に分解し、要素 → 行のリストを持つ。本の巻末索引と同じ形。
- JSONB の包含検索（[JSONB](./08-jsonb.md)）、配列の `@>` `&&`、全文検索の `@@`（[全文検索](./09-fulltext-search.md)）に使う。
- `pg_trgm` と組み合わせると `LIKE '%abc%'`（中間一致）にも効く。

```sql
CREATE INDEX idx_tags ON articles USING GIN (tags);          -- 配列
CREATE INDEX idx_attrs ON customers USING GIN (attributes);  -- JSONB
```

弱点は書き込み。1行の INSERT で多数の要素を更新するため遅い。これを和らげるため、新しい要素はまず保留リスト（pending list、`fastupdate`）に貯めて後でまとめて反映する。保留リストが大きいと検索が遅くなるので、`gin_pending_list_limit`（既定 4MB）や VACUUM で調整する。

## 7. BRIN ― 巨大テーブルを小さな要約で

- 連続するブロック（既定 128 ページ）ごとに、列の最小値・最大値だけを記録する。
- 「この範囲のブロックに目的の値は無い」と分かったブロックを読み飛ばす。
- サイズは B-Tree の数百分の一以下になることもある。
- 効くのは、値と物理的な並びが揃っているときだけ。追記型のログで `created_at` が時刻順に並んでいる、など。

```sql
CREATE INDEX idx_logs_created_brin ON logs USING BRIN (created_at);

-- 物理順との相関（1 または -1 に近いほど BRIN 向き）
SELECT attname, correlation FROM pg_stats
WHERE tablename = 'logs' AND attname = 'created_at';
```

UPDATE や DELETE で並びが崩れると効かなくなる。PostgreSQL 14 からは、外れ値に強い `minmax_multi` や、等価検索向けの `bloom` 演算子クラスもある。

## 8. 方式以外の工夫

| 工夫 | 例 | 用途 |
| --- | --- | --- |
| 式インデックス | `(lower(email))` | 関数を通した値で検索する |
| 部分インデックス | `WHERE status = 'pending'` | 一部の行だけを索引する（[Partial Index](./07-partial-index.md)） |
| `CONCURRENTLY` | `CREATE INDEX CONCURRENTLY ...` | 書き込みを止めずに作る（時間はかかる） |

## 9. 選び方の手順

1. 遅いクエリの WHERE・ORDER BY で使っている演算子を書き出す。
2. 早見表から、その演算子に効く方式を選ぶ。
3. 作ったら `EXPLAIN (ANALYZE, BUFFERS)` で、実際に使われているか・読んだページ数が減ったかを確かめる。
4. インデックスは書き込みを遅くし、容量も食う。使われていないものは `pg_stat_user_indexes.idx_scan` で見つけて消す。

## 参考

- [Index Types](https://www.postgresql.org/docs/current/indexes-types.html)
- [GIN Indexes](https://www.postgresql.org/docs/current/gin.html)
- [BRIN Indexes](https://www.postgresql.org/docs/current/brin.html)
