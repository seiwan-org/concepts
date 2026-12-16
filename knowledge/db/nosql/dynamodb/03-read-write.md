# 読み書きの API ― GetItem・Query・Scan と条件付き書き込み

対象: [02 章](./02-data-model.md) を読んだ人
ゴール: やりたい読み書きに対してどの API を使うかを選べ、Query と Scan の違い・フィルタ式の落とし穴・条件付き書き込みの使いどころを説明できるようになる

---

## 1. API の全体像

| 分類 | API | すること |
| --- | --- | --- |
| 1件の読み書き | `GetItem` | 主キーを指定して1件読む |
| | `PutItem` | 1件を丸ごと書く（同じキーがあれば置き換える） |
| | `UpdateItem` | 1件の一部の属性を変える（無ければ作る） |
| | `DeleteItem` | 1件消す |
| 複数件の読み取り | `Query` | 1つのパーティションキーの中を、ソートキー順に読む |
| | `Scan` | テーブル（またはインデックス）を端から全部読む |
| まとめて | `BatchGetItem` / `BatchWriteItem` | 複数の読み・書きを1リクエストにまとめる（原子的ではない） |
| トランザクション | `TransactGetItems` / `TransactWriteItems` | 複数の項目を全部成功か全部失敗かで扱う |

SQL 風に書ける PartiQL もありますが、裏で動くのは上の API と同じです。`WHERE` にパーティションキーが無ければ Scan になる点は変わりません。

## 2. 1件の読み書き

以下は AWS CLI の例です。テーブル `Orders` の主キーは `customerId`（PK）＋ `orderId`（SK）とします。

```bash
# 1件読む
aws dynamodb get-item --table-name Orders \
  --key '{"customerId": {"S": "c-42"}, "orderId": {"S": "1042"}}'

# 一部の属性だけ変える
aws dynamodb update-item --table-name Orders \
  --key '{"customerId": {"S": "c-42"}, "orderId": {"S": "1042"}}' \
  --update-expression 'SET #st = :s' \
  --expression-attribute-names '{"#st": "status"}' \
  --expression-attribute-values '{":s": {"S": "SHIPPED"}}'
```

- `PutItem` は **置き換え** です。既存の項目に無い属性だけ足すつもりで呼ぶと、ほかの属性が消えます。一部を変えるなら `UpdateItem` を使います
- `#st` と `:s` はプレースホルダです。`status` や `name` のように予約語と重なる属性名は式に直接書けないので、`#` 付きの別名に置き換えます。値は必ず `:` 付きで渡します
- `UpdateItem` の `ADD` を使うと、読まずに数値を増減できます（`ADD viewCount :one`）。カウンターを「読んで＋1して書く」と競合で数え落としますが、`ADD` は DynamoDB の中で原子的に処理されます

## 3. Query ― パーティションの中を読む

Query は **パーティションキーを「＝」で1つ指定** し、必要ならソートキーに条件を付けます。

```bash
# 顧客 c-42 の注文のうち、orderId が 1040 以降のものを新しい順に 10 件
aws dynamodb query --table-name Orders \
  --key-condition-expression 'customerId = :c AND orderId >= :o' \
  --expression-attribute-values '{":c": {"S": "c-42"}, ":o": {"S": "1040"}}' \
  --no-scan-index-forward --limit 10
```

| ソートキーに使える条件 | 例 |
| --- | --- |
| 比較 | `=`、`<`、`<=`、`>`、`>=` |
| 範囲 | `BETWEEN :a AND :b` |
| 前方一致 | `begins_with(sk, :prefix)` |

- 結果はソートキーの昇順。`ScanIndexForward=false` で降順にできる
- 後方一致・部分一致はできない。前方一致が使えることが、ソートキーを `ORDER#2026-12-01#1042` のように階層で組み立てる理由になる（[04 章 4 節](./04-indexes-and-key-design.md)）
- 読んだ分だけ課金されるので、ソートキーの条件で範囲を狭めるほど安く速い

## 4. Scan ― 全部読む

Scan はテーブルを端から端まで読みます。**100万件のテーブルから1件を探しても、100万件分の読み取りコストがかかります**。

使ってよい場面は限られます。

- データ移行・一括エクスポート・たまに動かすバッチ
- 件数が少ないと分かっているテーブル（マスタなど）

アプリの通常のリクエストで Scan が出てきたら、キー設計かインデックスを見直す合図です。

## 5. フィルタ式の落とし穴

Query と Scan には、キー以外の属性で絞る **フィルタ式**（`FilterExpression`）があります。SQL の `WHERE` に見えますが、動きが違います。

```mermaid
flowchart TD
    read[キー条件で読む<br>ここで課金が決まる]
    filter[フィルタ式で捨てる]
    result[クライアントに返す]

    read --> filter --> result
```

- フィルタは **読んだ後** に掛かる。捨てられた項目の分も読み取りコストは取られる
- 「1000 件読んで 3 件だけ返る」Query は、3 件分ではなく 1000 件分の料金と時間がかかる
- フィルタ式は転送量を減らす道具であって、検索を速くする道具ではない。絞り込みたい属性はキーかインデックスに入れる

## 6. 読み取りの整合性

| | 結果整合性のある読み取り（既定） | 強い整合性のある読み取り |
| --- | --- | --- |
| 直前の書き込みが見えるか | 見えないことがある（少し待てば見える） | 必ず見える |
| コスト | 半分 | 1倍 |
| 使える場所 | テーブル・LSI・GSI | テーブル・LSI（**GSI では使えない**） |
| 指定 | 何もしない | `ConsistentRead=true` |

「書いた直後に読み直して画面に出す」ような箇所だけ強い整合性にし、それ以外は既定のままにするのが普通です。考え方は [nosql/basics 01 章 4 節](../basics/01-what-is-nosql.md) を参照。

出典: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html

## 7. 1MB の上限とページング

Query と Scan は、**1回の応答で読めるのが 1MB まで** です。続きがあるときは応答に `LastEvaluatedKey` が入るので、それを次のリクエストの `ExclusiveStartKey` に渡して続きを読みます。

- `LastEvaluatedKey` が無くなるまで繰り返すのが「全部読む」の正しい形。1回呼んで終わりにすると、データが増えたときに黙って欠ける
- 1MB はフィルタを掛ける前の量。フィルタで全部捨てられると、**結果が 0 件なのに `LastEvaluatedKey` がある** 応答が返ることがある。「0 件なら終わり」と判定してはいけない
- `Limit` も読む件数の上限であり、フィルタ後の件数ではない
- SDK のページネーター（boto3 の `get_paginator`、AWS SDK for JavaScript の `paginateQuery` など）を使うと繰り返しを任せられる

一覧画面の「次へ」は、この `LastEvaluatedKey` をカーソルとして使います。オフセット指定（「101 件目から」）はできません。方式の比較は [paging](../../fundamentals/paging/README.md) を参照。

## 8. 条件付き書き込み

`PutItem`・`UpdateItem`・`DeleteItem` には **条件式**（`ConditionExpression`）を付けられます。条件を満たさなければ書き込みは失敗し、`ConditionalCheckFailedException` が返ります。「読んで確かめてから書く」を1回の原子的な操作にできます。

| やりたいこと | 条件式 |
| --- | --- |
| 無いときだけ作る（重複登録を防ぐ） | `attribute_not_exists(customerId)` |
| 在庫があるときだけ減らす | `stock >= :n` |
| 自分が読んだ版から変わっていなければ更新（楽観ロック） | `version = :expected` |

楽観ロックは、項目に `version` 属性を持たせ、更新のたびに `version = :expected` を条件に `SET version = :next` する形です。RDB の行ロックに当たる機能は無いので、同時更新の制御は条件付き書き込みで行います。

## 9. バッチとトランザクション

| | バッチ | トランザクション |
| --- | --- | --- |
| API | `BatchGetItem`・`BatchWriteItem` | `TransactGetItems`・`TransactWriteItems` |
| 目的 | 通信の往復を減らす | 全部成功か全部失敗かにする |
| 原子性 | **なし**（一部だけ成功することがある） | あり |
| 上限 | 読み 100 項目・書き 25 項目、どちらも 16MB | 100 項目・4MB |
| コスト | 1件ずつ呼ぶのと同じ | 読み書きとも 2 倍 |

- バッチは、処理しきれなかった分が `UnprocessedItems`（読みは `UnprocessedKeys`）で返る。**これを見て再送しないと、書いたつもりのデータが欠ける**
- `BatchWriteItem` にできるのは Put と Delete だけ。Update と条件式は使えない
- トランザクションは複数テーブルにまたがれる。「注文を作る」と「在庫を減らす（条件付き）」を1つにまとめる、といった使い方をする
- トランザクションが使えても、RDB のように長い対話的トランザクション（BEGIN して途中で読んで判断して COMMIT）はできない。1リクエストに操作を全部入れて送る形だけ

出典:

- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Constraints.html
- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/read-write-operations.html

## 10. まとめ

- 1件は `GetItem`、パーティション内の複数件は `Query`。`Scan` は通常のリクエストでは使わない
- フィルタ式は読んだ後に掛かる。コストは減らない
- Query / Scan は 1MB で切れる。`LastEvaluatedKey` が無くなるまで読む
- 同時更新の制御は条件付き書き込みで行う
