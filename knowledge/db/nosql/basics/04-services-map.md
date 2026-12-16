# 個別サービスへの橋渡し ― DynamoDB・Cosmos DB を読む前に

対象: このトピックの 01〜03 章を読んだ人
ゴール: DynamoDB・Cosmos DB などの主要サービスがどの種類に当たり、01〜03 章の概念がそれぞれ何という用語になるかを対応づけられるようになる

---

## 1. 主要サービスの位置付け

| サービス | 提供元 | 種類 | 特徴 |
| --- | --- | --- | --- |
| Amazon DynamoDB | AWS | キーバリュー＋ドキュメント | フルマネージド・サーバーレス。キー設計がすべて |
| Azure Cosmos DB | Microsoft | マルチモデル（API で選ぶ） | グローバル分散・5段階の整合性・RU 課金 |
| MongoDB（Atlas） | MongoDB | ドキュメント | 豊富なクエリ・集計パイプライン |
| Firestore | Google | ドキュメント | モバイル・Web からの直接アクセスとリアルタイム同期 |
| Apache Cassandra | OSS | ワイドカラム | マスターレス・書き込みに強い |
| Redis | OSS ほか | キーバリュー（インメモリ） | キャッシュ・セッション・ランキング |

Cosmos DB は API を選んで使います。ネイティブの **API for NoSQL**（ドキュメント・SQL 風クエリ）のほか、MongoDB・Apache Cassandra・Apache Gremlin（グラフ）・Table の各 API があります。
出典: https://learn.microsoft.com/azure/cosmos-db/choose-api

## 2. 用語対応表

01〜03 章の概念が、各サービスで何と呼ばれるかの対応です。

| 概念 | RDB（参考） | DynamoDB | Cosmos DB（API for NoSQL） | MongoDB |
| --- | --- | --- | --- | --- |
| データの入れ物 | テーブル | テーブル | データベース → コンテナー | データベース → コレクション |
| 1件 | 行 | 項目（item） | 項目（item） | ドキュメント |
| 分割のキー | （シャーディングキー） | パーティションキー | パーティションキー | シャードキー |
| パーティション内の並び | （主キー・インデックス） | ソートキー | （なし。`id` で一意。並びはクエリの ORDER BY） | — |
| 別キーでの検索 | インデックス | GSI / LSI | インデックスポリシー（既定で全プロパティ） | インデックス |
| 1件のサイズ上限 | — | 400KB | 2MB | 16MB |
| 整合性の選択 | 分離レベル | 読み取りごとに結果整合 / 強い整合 | アカウント既定＋リクエストで5段階 | read concern / write concern |
| トランザクション | 複数表の ACID | `TransactWriteItems` など（最大 100 項目） | 同一論理パーティション内（ストアドプロシージャ・トランザクションバッチ） | マルチドキュメントトランザクション |
| 課金の単位 | インスタンス | RCU / WCU またはオンデマンド | RU（Request Unit） | クラスターサイズ（Atlas） |
| 変更の購読 | （論理レプリケーション） | DynamoDB Streams | 変更フィード | Change Streams |

出典:

- DynamoDB の主要概念: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.CoreComponents.html
- DynamoDB の読み取り整合性: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html
- DynamoDB のクォータ（項目サイズ・トランザクション）: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ServiceQuotas.html
- Cosmos DB の整合性レベル: https://learn.microsoft.com/azure/cosmos-db/consistency-levels
- Cosmos DB のパーティション分割: https://learn.microsoft.com/azure/cosmos-db/partitioning-overview
- Cosmos DB のサービスクォータ: https://learn.microsoft.com/azure/cosmos-db/concepts-limits

## 3. DynamoDB を読むときの観点

- **キー設計**: パーティションキー＋ソートキーで、アクセスパターンをどう1回のクエリにするか（[03 章 3 節](./03-data-modeling.md)）
- **シングルテーブル設計**: 複数のエンティティを1テーブルに入れる理由と是非
- **GSI の使い方**: 別のアクセスパターンを足す方法と、そのコスト・結果整合
- **キャパシティモード**: オンデマンドとプロビジョンドの違い、スロットリング
- **Streams**: 変更を Lambda などにつなぐ

## 4. Cosmos DB を読むときの観点

- **API の選択**: なぜ API for NoSQL が基本で、他の API は移行用途が多いのか
- **パーティションキー**: 論理パーティション（同じキーのデータ。上限 20GB）と物理パーティションの関係
- **整合性レベル**: 5段階それぞれの意味と、既定の Session を選ぶ理由（[01 章 4 節](./01-what-is-nosql.md)）
- **RU**: 何をすると RU が増えるか、プロビジョンド・オートスケール・サーバーレスの違い
- **グローバル分散**: 複数リージョン書き込みと競合解決

## 5. 共通して確かめること

どのサービスでも、次の5つを押さえれば設計の話についていけます。

1. データの形（キーバリュー・ドキュメント・…）
2. パーティションキーとその制約（サイズ上限・ホットパーティション）
3. パーティションキー以外で引く方法（インデックス）とそのコスト
4. 整合性とトランザクションの範囲
5. 課金の単位と、高くつく操作（全件走査・クロスパーティション）

Redis は [redis/basics](../../redis/basics/README.md) で掘り下げています。
