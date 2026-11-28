# LISTEN / NOTIFY ― DB 経由でイベントを知らせる

対象: DB の変更をきっかけに、他のプロセス（Worker・WebSocket サーバーなど）を動かしたい開発者
ゴール: LISTEN / NOTIFY の配送の保証範囲と制約を理解し、ポーリングや永続キューとの使い分けを判断できる

## 1. 何ができるか

PostgreSQL に組み込まれた Pub/Sub。チャンネル名を決めて、受信側が `LISTEN`、送信側が `NOTIFY` する。

```sql
-- 受信側（接続を開いたままにする）
LISTEN reservation_created;

-- 送信側
NOTIFY reservation_created, '12345';
-- 関数形式（パラメータを渡せる）
SELECT pg_notify('reservation_created', '12345');
```

受信側のドライバには、チャンネル名・ペイロード・送信元のプロセス ID が届く。

## 2. トランザクションとの関係

| 状況 | 挙動 |
| --- | --- |
| トランザクション内で NOTIFY | コミットした時点で配送される |
| ロールバック | 配送されない |
| 同じトランザクションで同じチャンネル・同じペイロードを複数回 | 1回にまとめられることがある |
| 受信側がトランザクションの途中 | そのトランザクションが終わるまで受け取らない |

「コミットされた変更だけが通知される」ので、受信側が通知を受けて SELECT すれば、必ずその変更が見える。

## 3. トリガーと組み合わせる

```sql
CREATE FUNCTION notify_reservation_created() RETURNS trigger AS $$
BEGIN
    PERFORM pg_notify('reservation_created', NEW.id::text);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reservation_created
AFTER INSERT ON reservations
FOR EACH ROW EXECUTE FUNCTION notify_reservation_created();
```

> `reservations` に行が挿入されるたびに、その ID を `reservation_created` チャンネルへ通知する。アプリのどの経路から挿入しても通知が出る。

## 4. 制約

| 制約 | 内容 |
| --- | --- |
| ペイロードの大きさ | 既定で 8000 バイト未満。行全体ではなく ID だけを送り、受信側で SELECT する |
| 永続化されない | 受信側が切断中・未起動の間の通知は失われる。再送もない |
| 受信者がいない | 誰も LISTEN していなければ捨てられる |
| キューの上限 | 未読の通知は共有キュー（既定 8GB）に溜まる。長いトランザクションの受信者がいると消化されず、満杯になると NOTIFY がコミット時に失敗する |
| 接続の維持 | 受信側は専用の接続を持ち続ける。PgBouncer のトランザクションモードでは LISTEN が使えない |
| 大量の通知 | 1秒に数万件のような流量には向かない |

## 5. 取りこぼしに強くする ― 通知 + 追いつき処理

通知は「何か変わったかもしれない」という合図として使い、正解はテーブルから読む。

1. 受信側は起動時・再接続時に、テーブルから未処理の行をまとめて処理する（追いつき）。
2. 以降は通知が来たら、未処理の行を読みに行く。
3. 念のため、数分おきのポーリングも併用する。

こうすると、通知が失われても次の追いつき処理かポーリングで拾える。[SKIP LOCKED](./03-skip-locked.md) のジョブキューで「新しいジョブが入った」と Worker を起こす使い方が代表例。

## 6. 他の方法との比較

| 方法 | 遅延 | 取りこぼし | 追加インフラ |
| --- | --- | --- | --- |
| ポーリング（数秒おきに SELECT） | ポーリング間隔ぶん | 無い | 無し |
| LISTEN / NOTIFY | ほぼ即時 | 切断中は失われる | 無し |
| 論理レプリケーション・CDC | ほぼ即時 | 無い（スロットが保持） | Debezium など（[論理レプリケーション](./11-logical-replication.md)） |
| Outbox + 外部キュー（SQS・Kafka） | 数秒程度 | 無い | キューサービス |

画面のリアルタイム更新やキャッシュの破棄など、「失われても次で取り戻せる」用途に向く。課金や在庫など取りこぼしが許されない連携には、永続化される仕組みを使う。

## 参考

- [NOTIFY](https://www.postgresql.org/docs/current/sql-notify.html)
- [LISTEN](https://www.postgresql.org/docs/current/sql-listen.html)
