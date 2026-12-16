# JSONB ― 柔軟な属性を RDB のまま持つ

対象: 項目が顧客ごと・商品ごとに変わるデータを扱いたい開発者
ゴール: JSONB の演算子・インデックス・制約を使いこなし、通常カラムとの使い分けを判断できる

## 1. JSON と JSONB

| 観点 | json | jsonb |
| --- | --- | --- |
| 保存形式 | 入力テキストそのまま | 分解したバイナリ |
| 空白・キーの順序 | 保持する | 保持しない |
| 重複キー | 全て保持する | 最後の値だけ残る |
| 書き込み | 速い（変換なし） | やや遅い（変換あり） |
| 読み取り・検索 | 毎回パースするので遅い | 速い |
| インデックス | ほぼ使えない | GIN などが使える |

入力をそのまま保管したい（監査ログなど）以外は jsonb を使う。

## 2. 演算子

```sql
-- 例のデータ
-- attributes = {"membership": "gold", "age": 34, "tags": ["vip", "early"], "address": {"city": "Tokyo"}}
```

| 演算子 | 意味 | 例 | 結果 |
| --- | --- | --- | --- |
| `->` | キーで取り出す（jsonb のまま） | `attributes -> 'address'` | `{"city": "Tokyo"}` |
| `->>` | キーで取り出す（text） | `attributes ->> 'membership'` | `gold` |
| `#>` / `#>>` | パスで取り出す | `attributes #>> '{address,city}'` | `Tokyo` |
| `@>` | 左が右を含む | `attributes @> '{"membership":"gold"}'` | true |
| `?` | キーが存在する | `attributes ? 'age'` | true |
| `?\|` / `?&` | いずれか／全てのキーが存在する | `attributes ?& array['age','tags']` | true |
| `@?` | JSONPath に合う要素があるか | `attributes @? '$.tags[*] ? (@ == "vip")'` | true |
| `@@` | JSONPath の述語が真か | `attributes @@ '$.age > 30'` | true |

PostgreSQL 14 からは `attributes['membership']` のような添字でも読み書きできる。

## 3. 更新

```sql
-- キーを追加・上書き
UPDATE customers SET attributes = attributes || '{"membership": "platinum"}' WHERE id = 1;
-- 入れ子の値を変更
UPDATE customers SET attributes = jsonb_set(attributes, '{address,city}', '"Osaka"') WHERE id = 1;
-- キーを削除
UPDATE customers SET attributes = attributes - 'tags' WHERE id = 1;
```

どの書き方でも、内部では JSONB の値全体を書き直す。大きな JSONB（約2KB 超は TOAST という別領域に保存される）を頻繁に部分更新すると重い。

## 4. インデックス

| 方法 | 作り方 | 効く検索 | 特徴 |
| --- | --- | --- | --- |
| GIN（jsonb_ops） | `USING GIN (attributes)` | `@>` `?` `?\|` `?&` `@?` `@@` | 汎用。キーの存在検索にも効く |
| GIN（jsonb_path_ops） | `USING GIN (attributes jsonb_path_ops)` | `@>` `@?` `@@` | 小さく速い。キーの存在検索には効かない |
| B-Tree 式インデックス | `((attributes ->> 'membership'))` | `=` `<` `>`・ソート | 特定のキーだけを狙う。最も小さい |

```sql
CREATE INDEX idx_attrs_gin  ON customers USING GIN (attributes jsonb_path_ops);
CREATE INDEX idx_membership ON customers ((attributes ->> 'membership'));
```

- `attributes @> '{"membership":"gold"}'` は GIN で速くなる。
- `attributes ->> 'membership' = 'gold'` は GIN では速くならず、式インデックスが要る。書き方とインデックスを揃える。

## 5. 型と必須項目を守る

JSONB の中身は自由なので、守りたいルールは CHECK 制約で書く。

```sql
ALTER TABLE customers ADD CONSTRAINT attrs_is_object
    CHECK (jsonb_typeof(attributes) = 'object');

ALTER TABLE customers ADD CONSTRAINT attrs_age_is_number
    CHECK (NOT attributes ? 'age' OR jsonb_typeof(attributes -> 'age') = 'number');
```

よく使うキーは生成列で通常カラムとして取り出すと、型が付き、インデックス・外部キーも普通に使える。

```sql
ALTER TABLE customers
    ADD COLUMN membership TEXT GENERATED ALWAYS AS (attributes ->> 'membership') STORED;
```

## 6. 通常カラムとの使い分け

| JSONB が向く | 通常カラムが向く |
| --- | --- |
| 顧客ごとに異なるカスタム項目（CRM など） | 全行が持つ主要な属性 |
| 外部 API のレスポンスを丸ごと保管する | JOIN・外部キーに使う |
| 項目の追加が頻繁で、スキーマ変更を避けたい | 頻繁に部分更新する |
| 検索は特定の数キーに限られる | 集計・統計で正確な見積もりが欲しい |

統計情報はキー単位では取られないため、`attributes ->> 'x' = ...` の行数見積もりは外れやすい。実行計画が崩れたら、式インデックスを作る（式にも統計が取られる）か、通常カラムに切り出す。

## 7. ドキュメント DB との比較

MongoDB などと比べると、JSONB は「トランザクション・JOIN・制約と同じ場所で柔軟なデータを持てる」点が強い。逆に、巨大なドキュメントの部分更新や水平分散は得意ではない（[nosql/basics](../../nosql/basics/README.md)）。

## 参考

- [JSON Types](https://www.postgresql.org/docs/current/datatype-json.html)
- [JSON Functions and Operators](https://www.postgresql.org/docs/current/functions-json.html)
