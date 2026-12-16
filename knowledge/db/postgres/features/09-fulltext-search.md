# 全文検索 ― tsvector / tsquery と日本語の壁

対象: 記事やメモの検索を、Elasticsearch などを足す前に PostgreSQL で済ませたい開発者
ゴール: 組み込み全文検索の部品（tsvector・tsquery・ランキング・GIN）を使えるようになり、日本語ではどの拡張を選ぶかを判断できる

検索エンジン一般の仕組み（転置インデックス・トークン化）は [index の 06](../../fundamentals/index/07-fulltext.md) を参照。

## 1. LIKE では足りない理由

| 観点 | `LIKE '%検索%'` | 全文検索 |
| --- | --- | --- |
| 速さ | 全行を走査する（pg_trgm なしの場合） | GIN インデックスで速い |
| 語形変化 | `run` で `running` は見つからない | 語幹にそろえて一致させる（英語など） |
| 複数語・否定 | 書きにくい | `AND` `OR` `NOT`・フレーズ検索 |
| 並び順 | 無い | 関連度でランキングできる |

## 2. 部品

| 部品 | 役割 | 例 |
| --- | --- | --- |
| `tsvector` | 文書を正規化した語の集合（位置つき） | `to_tsvector('english', 'The cats are running')` → `'cat':2 'run':4` |
| `tsquery` | 検索条件 | `to_tsquery('english', 'cat & run')` |
| `@@` | 一致判定 | `tsvector @@ tsquery` |
| 辞書設定 | 言語ごとのトークン化・語幹処理・ストップワード | `'english'`・`'simple'` |

`to_tsvector` は、ストップワード（the・are）を落とし、語幹（cats → cat、running → run）にそろえる。

## 3. 検索条件の作り方

| 関数 | 入力 | 用途 |
| --- | --- | --- |
| `to_tsquery` | `'cat & (dog \| bird) & !fish'` | 演算子を自分で書く。構文エラーになりうる |
| `plainto_tsquery` | `'cat dog'` | 全ての語を AND する |
| `phraseto_tsquery` | `'big cat'` | 語の並びも一致させる |
| `websearch_to_tsquery` | `'"big cat" or dog -fish'` | 検索窓に入れた文字列をそのまま渡せる（PostgreSQL 11+） |

ユーザー入力を渡すなら、エラーにならない `websearch_to_tsquery` が扱いやすい。

## 4. テーブル設計

```sql
CREATE TABLE articles (
    id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title  TEXT NOT NULL,
    body   TEXT NOT NULL,
    search TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('english', title), 'A') ||
        setweight(to_tsvector('english', body),  'B')
    ) STORED
);

CREATE INDEX idx_articles_search ON articles USING GIN (search);
```

- 生成列にしておくと、title・body を更新すれば自動で作り直される。
- `setweight` で、タイトルの一致を本文の一致より重く扱える（A > B > C > D）。

## 5. 検索・ランキング・ハイライト

```sql
SELECT id, title,
       ts_rank(search, q) AS rank,
       ts_headline('english', body, q) AS snippet
FROM articles, websearch_to_tsquery('english', 'postgres index') AS q
WHERE search @@ q
ORDER BY rank DESC
LIMIT 20;
```

- `ts_rank` は語の出現頻度と重みから関連度を計算する（`ts_rank_cd` は語同士の近さも考慮する）。
- `ts_headline` は一致した語を `<b>` で囲んだ抜粋を返す。全文を再解析するので重い。表示する20件だけに使う。

## 6. 日本語の壁

組み込みのパーサーは空白と記号で語を区切る。日本語は語の間に空白が無いので、`'全文検索の仕組み'` が1語になってしまい、「検索」で見つからない。

| 方法 | 仕組み | 長所 | 短所 |
| --- | --- | --- | --- |
| pg_trgm | 3文字ずつ切る（トライグラム） | 標準の contrib で、多くのマネージド DB で使える。`LIKE '%…%'` を GIN で速くできる | 2文字以下の語ではインデックスが効きにくい。日本語の2文字語（「検索」など）に弱い |
| pg_bigm | 2文字ずつ切る（バイグラム） | 日本語の短い語にも効く | マネージド DB での提供は限られる |
| PGroonga | 全文検索エンジン Groonga を組み込む | 高速・高機能、形態素解析も可 | 導入できる環境が限られる |
| アプリで分かち書き | MeCab や Sudachi で分かち書きしてから `to_tsvector('simple', …)` | 組み込みの仕組みのまま使える | 書き込み時・検索時の両方で同じ処理が要る |

```sql
-- pg_trgm で部分一致を速くする
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX idx_articles_body_trgm ON articles USING GIN (body gin_trgm_ops);
SELECT * FROM articles WHERE body LIKE '%全文検索%';
```

## 7. 専用の検索エンジンを検討する目安

- 表記ゆれ・同義語・あいまい検索・ファセットを本格的に作り込みたい。
- 数千万件以上の文書を高い頻度で検索する。
- 検索負荷を業務 DB から切り離したい。

それ以外なら、まず PostgreSQL の全文検索か pg_trgm で足りるかを試す価値がある。

## 参考

- [Full Text Search](https://www.postgresql.org/docs/current/textsearch.html)
- [pg_trgm](https://www.postgresql.org/docs/current/pgtrgm.html)
