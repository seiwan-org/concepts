# データ型とコマンド ― 値の形を選ぶと、使える操作が決まる

対象: [01 章](./01-what-is-redis.md) を読んだ人
ゴール: 主要なデータ型の特徴と代表的なコマンドを知り、用途に合う型を選べるようになる。運用で事故になりやすい使い方を避けられるようになる

---

## 1. 全体像

| 型 | 値の形 | 代表コマンド | よくある用途 |
| --- | --- | --- | --- |
| String | 文字列・数値・バイナリ（最大 512MB） | `SET` `GET` `INCR` `SETNX` | キャッシュ、カウンター、ロック |
| Hash | フィールド → 値 の集まり | `HSET` `HGET` `HGETALL` `HINCRBY` | オブジェクト（ユーザー情報など） |
| List | 順序付きの並び（両端に出し入れ） | `LPUSH` `RPOP` `BLPOP` `LRANGE` | キュー、最新 N 件 |
| Set | 重複なしの集合 | `SADD` `SISMEMBER` `SINTER` | タグ、ユニークユーザー |
| Sorted Set | スコア付きの集合（スコア順に並ぶ） | `ZADD` `ZRANGE` `ZINCRBY` `ZRANK` | ランキング、時刻順の予定 |
| Stream | 追記専用のログ（ID 付きエントリ） | `XADD` `XREADGROUP` `XACK` | イベントログ、確実に処理するキュー |

このほか、ビット演算の **Bitmap**、ユニーク数を少ないメモリで概算する **HyperLogLog**、位置情報の **Geo**、Redis 8 で本体に入った **JSON**・**ベクトル集合** などがあります。
出典: https://redis.io/docs/latest/develop/data-types/

## 2. String

最も基本の型です。数値として扱える値には原子的な加算ができます。

```text
SET page:home "<html>..." EX 60   # 60 秒で消えるキャッシュ
GET page:home
INCR views:article:100            # 原子的に +1（読んで足して書く、の競合が起きない）
SET lock:order:9 "token" NX PX 30000   # 無いときだけ作る（ロック。03 章）
```

## 3. Hash

1 つのキーの中にフィールドを複数持ちます。オブジェクトを JSON 文字列で String に入れる方法と比べ、**フィールド単位で読み書きできる** のが利点です。

```text
HSET user:42 name Alice plan pro
HINCRBY user:42 login_count 1
HGET user:42 plan
```

## 4. List と Sorted Set

```text
# List: 新しいものを先頭に入れ、最新 10 件だけ残す
LPUSH timeline:42 "post:901"
LTRIM timeline:42 0 9

# Sorted Set: スコアで並ぶ。ランキングの上位 3 件
ZINCRBY ranking:2026-11 50 "alice"
ZREVRANGE ranking:2026-11 0 2 WITHSCORES
```

Sorted Set はスコアの更新も順位の取得も O(log N) で、RDB で `ORDER BY score DESC LIMIT 3` を毎回実行するより軽く済みます。

## 5. キーの命名と TTL

Redis にはテーブルもスキーマもないので、**キー名で種類を表す** のが慣習です。

```text
{用途}:{エンティティ}:{ID}[:{属性}]
例) cache:user:42   session:abc123   ranking:2026-11
```

- 区切りは `:` が一般的（ツールがフォルダ風に表示してくれる）
- **TTL（有効期限）** を付けたキーは期限が来ると自動で消える。`SET ... EX 秒` または `EXPIRE キー 秒`
- キャッシュには原則 TTL を付ける。付け忘れるとメモリが埋まり続ける

## 6. 運用で事故になりやすいこと

コマンドはシングルスレッドで1つずつ実行されるので、**重いコマンドは全クライアントを待たせます**。

| 避けること | 代わりに |
| --- | --- |
| `KEYS *`（全キーを走査） | `SCAN`（少しずつカーソルで走査） |
| 巨大なキー（要素数百万の Hash・List など、いわゆる big key） | キーを分割する。`HSCAN` などで少しずつ読む |
| 巨大なキーの `DEL` | `UNLINK`（解放をバックグラウンドで行う） |
| 1 件ずつ往復する大量のコマンド | パイプライン（まとめて送る）、`MGET` / `MSET` |

## 7. 複数コマンドをまとめて原子的に実行する

| 方法 | 内容 |
| --- | --- |
| `MULTI` / `EXEC` | コマンドをキューに積んで、まとめて実行する。途中に他のコマンドが割り込まない。ロールバックはない |
| `WATCH` | `MULTI` の前に監視したキーが変わっていたら `EXEC` を失敗させる（楽観ロック） |
| Lua スクリプト（`EVAL`）・Functions | 「読んで判定して書く」をサーバー側で1つの処理として実行する |

「値を読んで、条件を満たすときだけ更新する」処理は、クライアントで GET → SET と分けると競合します。Lua スクリプトにまとめるのが定番です（[03 章](./03-use-cases.md) のレート制限・ロック解放）。
出典: https://redis.io/docs/latest/develop/interact/transactions/
