# 典型的な使い方 ― キャッシュから分散ロックまで

対象: [02 章](./02-data-types.md) を読んだ人
ゴール: Redis の代表的な使い方を、どの型・コマンドで実現するか、どこに落とし穴があるかとあわせて説明できるようになる

---

## 1. キャッシュ（Cache-Aside）

最も多い使い方です。アプリが「まず Redis、なければ DB から読んで Redis に入れる」を行います。

```mermaid
sequenceDiagram
    participant A as アプリ
    participant R as Redis
    participant D as DB
    A->>R: GET cache:user:42
    alt ヒット
        R-->>A: 値
    else ミス
        R-->>A: nil
        A->>D: SELECT ... WHERE id = 42
        D-->>A: 行
        A->>R: SET cache:user:42 値 EX 300
    end
```

更新時は **DB を更新してから、キャッシュを消す**（書き換えるより消すほうが、古い値で上書きする競合が起きにくい）のが基本です。

| 落とし穴 | 内容 | 対策 |
| --- | --- | --- |
| キャッシュスタンピード | 人気キーの期限切れの瞬間に、大量のリクエストが同時に DB へ行く | ロックで1つだけ再生成させる、期限前に裏で更新する |
| 期限の一斉切れ | 同じ TTL で一括投入したキーが同時に消える | TTL にランダムな幅（ジッター）を足す |
| 存在しないキーへの攻撃 | DB にも無い ID で毎回 DB まで行く | 「無い」という結果も短い TTL でキャッシュする |

### メモリが一杯になったら ― 追い出しポリシー

`maxmemory` に達したときの動きを `maxmemory-policy` で決めます。

| ポリシー | 動き |
| --- | --- |
| `noeviction` | 追い出さず、書き込みをエラーにする |
| `allkeys-lru` | 全キーから、最近使われていないものを消す |
| `allkeys-lfu` | 全キーから、使用頻度の低いものを消す |
| `volatile-lru` / `volatile-lfu` / `volatile-ttl` | TTL 付きのキーだけを対象に消す |

純粋なキャッシュなら `allkeys-lru`（または `allkeys-lfu`）が目安です。セッションなど消えると困るデータと同居させるなら、`volatile-*` にしてキャッシュ側だけに TTL を付ける、または Redis を分けます。
出典: https://redis.io/docs/latest/develop/reference/eviction/

## 2. セッションストア

Web アプリのログイン状態を、アプリサーバーの外に置きます。サーバーを何台に増やしても、どのサーバーからも同じセッションを読めます。

```text
HSET session:abc123 user_id 42 role admin
EXPIRE session:abc123 1800        # 30 分操作がなければ消える
```

アクセスのたびに `EXPIRE` し直すと「最後の操作から 30 分」になります。

## 3. ランキング

Sorted Set の得意分野です。

```text
ZINCRBY ranking:weekly 10 "alice"        # 点数を加算
ZREVRANGE ranking:weekly 0 9 WITHSCORES  # 上位 10 件
ZREVRANK ranking:weekly "alice"          # alice の順位（0 始まり）
```

## 4. レート制限

「1 ユーザー 1 分あたり 100 リクエストまで」のような制限です。最も簡単なのは固定ウィンドウ方式です。

```text
INCR rate:42:202611291030      # 分単位のキーでカウント
EXPIRE rate:42:202611291030 60 # 初回だけ有効期限を付ける
# 結果が 100 を超えたら拒否
```

`INCR` と `EXPIRE` の間で落ちると期限の無いキーが残るので、Lua スクリプトでまとめるか、`SET キー 0 EX 60 NX` で先に作っておきます。ウィンドウの境目でまとめて通ってしまうのが気になるなら、Sorted Set に時刻を入れるスライディングウィンドウ方式にします。

## 5. 分散ロック

複数のサーバーで「同じ注文を二重に処理しない」ためのロックです。

```text
# 取得: キーが無いときだけ作る。自分だけが知るトークンを入れ、期限を付ける
SET lock:order:9 "d1f3..." NX PX 30000
```

```lua
-- 解放: 自分のトークンのときだけ消す（他人のロックを消さない）
if redis.call("GET", KEYS[1]) == ARGV[1] then
  return redis.call("DEL", KEYS[1])
end
return 0
```

- 期限（`PX`）は必須。付けないと、取得したプロセスが落ちたときにロックが永遠に残る
- 処理が期限より長引くと、ロックが切れて別のプロセスが入ってくる。**正しさを Redis のロックだけに頼らない**（DB の一意制約や楽観ロックと組み合わせる）
- 複数の独立した Redis で多数決を取る Redlock というアルゴリズムもあるが、安全性には議論がある

出典: https://redis.io/docs/latest/develop/use/patterns/distributed-locks/

DB にすでに PostgreSQL があるなら、Advisory Lock や `SKIP LOCKED` で足りることも多いです（[postgres/features](../../postgres/features/README.md)）。

## 6. キューとメッセージング

| 方法 | 特徴 | 向く用途 |
| --- | --- | --- |
| List（`LPUSH` + `BRPOP`） | 単純。取り出した瞬間に消えるので、処理中に落ちるとメッセージを失う | 失っても困らない軽い処理 |
| Pub/Sub（`PUBLISH` / `SUBSCRIBE`） | その瞬間に購読している相手にだけ届く。保存されない | リアルタイム通知、キャッシュ無効化の通知 |
| Stream（`XADD` / `XREADGROUP` / `XACK`） | ログとして残る。コンシューマーグループで分担し、`XACK` するまで「処理中」として追跡される | 確実に処理したいジョブ、イベントログ |

本格的なメッセージング（長期保存・大量のファンアウト・厳密な順序保証）が要るなら、Kafka や SQS などの専用サービスを検討します。
