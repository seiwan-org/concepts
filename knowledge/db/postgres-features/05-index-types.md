# インデックス方式 ― データ特性に合わせて選ぶ

対象: B-Tree 以外のインデックスを使い分けたい開発者
ゴール: 用途ごとにどのインデックス方式を候補にするか判断できる

## 方式と用途

| 方式 | 用途 |
| --- | --- |
| B-Tree | 等価、範囲、ソート、Keyset Pagination |
| GIN (Generalized Inverted Index) | JSONB、配列、全文検索 |
| GiST (Generalized Search Tree) | 範囲、地理空間、近傍検索 |
| BRIN (Block Range Index) | 物理配置と相関の高い巨大ログ・時系列 |
| SP-GiST | 空間分割、プレフィックス検索 |
| Hash | 等価検索 |

## 選び方

実際の選択は演算子クラス、データ分布、更新頻度、実行計画で判断する。`EXPLAIN (ANALYZE, BUFFERS)` で確認する。

関連:

- インデックスの仕組みそのもの → [index](../index/README.md)
- 条件付きインデックス → [Partial Index](./06-partial-index.md)
- GiST の例 → [Range型](./02-range-types.md)、GIN の例 → [JSONB](./07-jsonb.md)

## 参考

- [Index Types](https://www.postgresql.org/docs/current/indexes-types.html)
