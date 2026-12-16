# WAL と論理レプリケーション ― 変更ログを他のシステムへ流す

対象: レプリカ・ゼロダウンタイム移行・CDC（変更データキャプチャ）を設計する開発者
ゴール: WAL・物理レプリケーション・論理レプリケーションの違いを説明でき、論理レプリケーションと CDC の落とし穴（スロットによるディスク逼迫など）を避けられる

## 1. WAL ― 全ての土台

WAL（Write-Ahead Log、先行書き込みログ）は、データファイルを書き換える前に「何を変えるか」を追記するログ。

| 用途 | 仕組み |
| --- | --- |
| クラッシュリカバリ | 落ちた後、最後のチェックポイントから WAL を再生して元に戻す |
| ポイントインタイムリカバリ（PITR） | ベースバックアップ + WAL のアーカイブで、任意の時刻に戻す |
| 物理レプリケーション | WAL をそのままスタンバイへ送り、同じ状態を再現する |
| 論理レプリケーション・CDC | WAL を「どのテーブルのどの行がどう変わったか」に解読して送る |

WAL に何を書くかは `wal_level` で決まる。`replica`（既定）は物理レプリケーションまで、`logical` にすると論理デコードに必要な情報も書く。

## 2. 物理と論理の違い

| 観点 | 物理（ストリーミング）レプリケーション | 論理レプリケーション |
| --- | --- | --- |
| 単位 | クラスタ全体（全 DB・全テーブル） | テーブル単位で選べる |
| 送るもの | ディスクのページの変更（バイト列） | 行の INSERT・UPDATE・DELETE |
| 複製先 | 読み取り専用のスタンバイ | 書き込み可能な普通の DB |
| バージョン | 同じメジャーバージョンが必要 | 異なるメジャーバージョン間でも可 |
| 主な用途 | 高可用性・読み取り分散 | 一部テーブルの連携・移行・CDC |
| DDL | 複製される | 複製されない |

## 3. 論理レプリケーションの使い方

```sql
-- 送信元（publisher）
CREATE PUBLICATION orders_pub FOR TABLE orders, order_items;

-- 受信先（subscriber）。テーブルは先に同じ定義で作っておく
CREATE SUBSCRIPTION orders_sub
    CONNECTION 'host=primary.example dbname=app user=replicator'
    PUBLICATION orders_pub;
```

- 購読を作ると、まず既存データを丸ごとコピーし（初期同期）、その後の変更を流し続ける。
- PostgreSQL 15 からは、行フィルタ（`WHERE (region = 'jp')`）や列リストで送る範囲を絞れる。

## 4. 論理レプリケーションの制約

| 制約 | 内容 |
| --- | --- |
| DDL は流れない | 列の追加などは両側で手動で行う。受信先を先に変える |
| シーケンス | シーケンスの現在値は複製されない（PostgreSQL 17 時点）。切り替え時に受信先の値を進める |
| 行の識別 | UPDATE・DELETE を流すには主キー（または REPLICA IDENTITY の設定）が必要 |
| 衝突 | 受信先でも書き込めるため、同じ行を両側で変えると UNIQUE 違反などで止まる |
| TRUNCATE | 流せるが、外部キーで参照されるテーブルには注意 |

## 5. レプリケーションスロット ― 最大の落とし穴

論理レプリケーションや CDC は、レプリケーションスロットで「どこまで読んだか」を記録する。読み手が止まっても、送信元はまだ読まれていない WAL を消さずに保持する。

| 起きること | 結果 |
| --- | --- |
| 受信先・CDC コネクタが止まる | WAL が溜まり続け、送信元のディスクが埋まる |
| 不要になったスロットを消し忘れる | 同上。さらに古い行バージョンも VACUUM で消せなくなる |

```sql
-- 各スロットが保持している WAL の量
SELECT slot_name, active,
       pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS retained
FROM pg_replication_slots;
```

- `max_slot_wal_keep_size` で保持する上限を決められる（超えるとスロットは無効になり、作り直しが要る）。
- `active = false` のまま放置されたスロットを監視・アラートの対象にする。

## 6. CDC（変更データキャプチャ）

論理デコードの仕組みを使い、DB の変更をイベントとして外部へ流す。

```text
PostgreSQL（WAL）→ 論理デコード（pgoutput）→ Debezium → Kafka → 検索エンジン・DWH・他サービス
```

| 使い道 | 例 |
| --- | --- |
| 検索インデックスの同期 | 商品テーブルの変更を検索エンジンへ反映する |
| DWH への取り込み | 夜間バッチの代わりに変更を随時送る |
| Transactional Outbox | 業務テーブルと同じトランザクションで outbox テーブルに書き、CDC で outbox だけを外部キューへ流す |

アプリからキューへ直接送る「二重書き込み」と違い、DB へのコミットとイベントの発行がずれない。[LISTEN / NOTIFY](./10-listen-notify.md) と違い、読み手が止まっていても変更は失われない。

## 7. ゼロダウンタイムに近いメジャーバージョンアップ

1. 新バージョンの DB を用意し、スキーマだけをコピーする。
2. 旧 → 新で論理レプリケーションを張り、初期同期を待つ。
3. 書き込みを短時間止め、差分が流れ切ったことを確かめる。
4. シーケンスの値を新側で進め、アプリの接続先を切り替える。

停止時間は手順3〜4の数分程度にできる。

## 参考

- [Write-Ahead Logging](https://www.postgresql.org/docs/current/wal-intro.html)
- [Logical Replication](https://www.postgresql.org/docs/current/logical-replication.html)
- [Replication Slots](https://www.postgresql.org/docs/current/warm-standby.html#STREAMING-REPLICATION-SLOTS)
