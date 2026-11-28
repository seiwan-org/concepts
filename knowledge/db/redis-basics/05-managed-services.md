# マネージドサービス ― ElastiCache・MemoryDB・Azure Managed Redis

対象: [04 章](./04-persistence-ha.md) まで読んだ人
ゴール: AWS・Azure の主要な Redis 系マネージドサービスの位置付けを知り、キャッシュ用途か正本用途かで選び分けられるようになる

---

## 1. 主要サービスの位置付け

| サービス | 提供元 | エンジン | 位置付け |
| --- | --- | --- | --- |
| Amazon ElastiCache | AWS | Valkey・Redis OSS・Memcached | キャッシュ。ノードを選ぶ構成とサーバーレスがある |
| Amazon MemoryDB | AWS | Valkey・Redis OSS | 耐久性のあるインメモリ DB。書き込みを複数 AZ のトランザクションログに残してから応答する |
| Azure Managed Redis | Microsoft | Redis Enterprise | Azure の現行サービス。ゾーン冗長が既定、アクティブ geo レプリケーション、モジュール（JSON・検索など） |
| Azure Cache for Redis | Microsoft | Redis OSS のフォーク | 旧サービス。廃止予定（下記） |
| Memorystore | Google | Valkey・Redis | GCP のマネージド版 |

出典:

- ElastiCache: https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html
- MemoryDB: https://docs.aws.amazon.com/memorydb/latest/devguide/what-is-memorydb.html
- Azure Managed Redis: https://learn.microsoft.com/azure/redis/overview

### Azure Cache for Redis の廃止

| 対象 | 廃止日 |
| --- | --- |
| Enterprise / Enterprise Flash レベル | 2027年3月31日 |
| Basic / Standard / Premium レベル | 2028年9月30日（10月1日から無効化） |

Microsoft は Azure Managed Redis への移行を勧めています。新規に作るなら Azure Managed Redis を選びます。
出典: https://learn.microsoft.com/azure/azure-cache-for-redis/retirement-faq

## 2. キャッシュか、正本か

[01 章 3 節](./01-what-is-redis.md) で「失うと困る正本データには向かない」と書きましたが、MemoryDB はその例外を狙ったサービスです。

| 用途 | 選ぶもの | 理由 |
| --- | --- | --- |
| DB の前に置くキャッシュ・セッション | ElastiCache / Azure Managed Redis | 消えても作り直せる。安くて速い |
| Redis のデータ構造を使う正本 DB（ランキングやカウンターを唯一の保存先にする） | MemoryDB | 書き込みが複数 AZ に永続化されてから返る。書き込みは ElastiCache より遅くなる |

## 3. 04 章の概念との対応

| 概念（04 章） | ElastiCache / MemoryDB | Azure Managed Redis |
| --- | --- | --- |
| Cluster（シャーディング） | クラスターモード有効（シャード） | クラスタリングポリシー（OSS / Enterprise など） |
| レプリカ＋自動フェイルオーバー | レプリカ・マルチ AZ | 高可用性（既定で有効） |
| 永続化 | バックアップ（スナップショット）。MemoryDB はトランザクションログ | データ永続化（RDB / AOF） |
| 追い出しポリシー | パラメータグループの `maxmemory-policy` | ポリシー設定 |
| 認証 | ユーザーと ACL、IAM 認証 | Microsoft Entra ID（推奨）、アクセスキー |

マネージドサービスでは、一部のコマンド（`CONFIG` など）が使えないことがあります。

## 4. 選ぶときに確かめること

1. **用途**: キャッシュか、正本か（ElastiCache か MemoryDB か）
2. **エンジン**: Valkey か Redis か。AWS では Valkey のほうが安い価格設定になっている
3. **構成**: Cluster が要るか（データ量・書き込み量）。Cluster ならキー設計にハッシュタグを考える
4. **追い出しポリシーと TTL**: メモリが一杯になったときに何が消えるか
5. **障害時の挙動**: フェイルオーバー中の数十秒の書き込み失敗と、非同期複製で失う直近の書き込みを、アプリが許容できるか
