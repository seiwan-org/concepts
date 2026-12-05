# クラウドの終了シーケンス ― ECS・ALB・Azure Container Apps・VM

対象: マネージドなコンテナ基盤や VM のオートスケールでアプリを動かす人
ゴール: 主要なクラウド基盤が「振り分け先から外す」と「停止の合図」をどの順で行うかを説明でき、それぞれのタイムアウトを設定できるようになる

---

## 1. 見るべきは3つ

基盤が変わっても、確かめることは同じです。

1. **振り分け先から外すのと、停止の合図（SIGTERM）は、どちらが先か**。外してから合図するなら、アプリ側で待つ必要は少ない。同時なら [06 章](./06-kubernetes.md) と同じく待つ工夫が要る。
2. **LB はどれだけ処理中の接続を待つか**（ドレイン、登録解除の遅延）。
3. **合図から強制終了までの猶予はどれだけか**。

## 2. Amazon ECS + ALB

ECS のサービスで、タスクが ALB のターゲットグループに登録されている場合、タスクの停止は次の順で進みます。

```mermaid
sequenceDiagram
    participant ECS
    participant ALB
    participant T as タスク
    ECS->>ALB: ターゲットを登録解除 (DEACTIVATING)
    Note over ALB,T: 登録解除の遅延 (既定 300 秒)<br>新しいリクエストは送らない<br>処理中の接続は待つ
    ALB-->>ECS: 登録解除が完了
    ECS->>T: SIGTERM (STOPPING)
    Note over T: stopTimeout (既定 30 秒)
    ECS->>T: SIGKILL
```

- ECS は **LB からの登録解除が終わってから SIGTERM を送ります**。Kubernetes と違い、外れる前に止まる隙間は基本的にありません。
- **登録解除の遅延（deregistration delay）** の既定は 300 秒です。登録解除中のターゲットに処理中のリクエストも接続も無くなれば、遅延を待たずに完了します。ただし keep-alive の接続が残っていると待ち続けるので、デプロイが毎回 5 分かかる原因になりがちです。API のようにリクエストが短いなら 30〜60 秒程度に下げるのが一般的です。
- 遅延が過ぎても残っている接続は、ALB が閉じます。その接続上のクライアントにはエラーが返ります。WebSocket のような長い接続は、遅延の間にアプリから閉じて再接続させます（[03 章](./03-http-server.md)）。
- **stopTimeout** は SIGTERM から SIGKILL までの猶予です。Fargate では既定 30 秒、最大 120 秒。EC2 起動タイプでは、未指定ならコンテナエージェントの `ECS_CONTAINER_STOP_TIMEOUT`（未設定なら 30 秒）が使われます。
- アプリ側の停止の期限（ASP.NET Core の `ShutdownTimeout`、Spring Boot の `timeout-per-shutdown-phase` など、既定 30 秒のものが多い）が stopTimeout と同じだと、期限いっぱいかかったときに SIGKILL とぶつかります。アプリ側を数秒短くします。

出典: [ALB — Deregistration delay](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-target-group-attributes.html#deregistration-delay)、[ECS task definition parameters — stopTimeout](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html)、[Deploy Blazor Server applications on Amazon ECS with AWS Fargate（タスク停止の順序）](https://aws.amazon.com/blogs/dotnet/deploy-blazor-server-applications-on-amazon-ecs-with-aws-fargate/)、[Graceful shutdowns with ECS](https://aws.amazon.com/blogs/containers/graceful-shutdowns-with-ecs/)

### EKS + ALB（AWS Load Balancer Controller）

Kubernetes の上で ALB を使う場合は、ECS とは逆に [06 章](./06-kubernetes.md) の並行して進む流れになります。ALB が Pod の IP を直接ターゲットにする IP モードでは、Pod の削除 → コントローラーが検知 → ALB の登録解除、という経路が kube-proxy より長いので、preStop の待ちを長め（数十秒程度）にし、`terminationGracePeriodSeconds` もそれに合わせて延ばします。

## 3. Azure Container Apps

- スケールイン、アプリの削除、リビジョンの非アクティブ化でコンテナが止まります。
- 止まるときにコンテナへ SIGTERM が送られ、既定では 30 秒以内に終わらなければ SIGKILL されます。
- 猶予は `terminationGracePeriodSeconds`（テンプレートのプロパティ）で変えられます。
- 新しいリビジョンへの切り替えでは、新しいリビジョンが準備できてからトラフィックが移り、古いリビジョンが止まります。振り分けの切り替えと SIGTERM の間の待ちは基盤側の実装に依存するので、SIGTERM を受けたあと数秒は受け付け続ける作りにしておくと安全です。

出典: [Application lifecycle management in Azure Container Apps — Shutdown](https://learn.microsoft.com/azure/container-apps/application-lifecycle-management#shutdown)

## 4. VM とオートスケールグループ

コンテナを使わず VM で動かす場合は、OS の停止（systemd がサービスに SIGTERM を送る）と LB からの切り離しを、オートスケールの仕組みでつなぎます。

| クラウド | 仕組み | 役割 |
| --- | --- | --- |
| AWS EC2 Auto Scaling | ライフサイクルフック（`Terminating:Wait`）＋ ALB の登録解除の遅延 | インスタンスを終了する前に、LB から外して処理中を待つ時間を取る |
| Azure VM Scale Sets | Terminate notification（Scheduled Events） | 削除前に通知を受け、処理を終えてから承認する |

スポットインスタンス・Spot VM の回収は、事前の通知が短い（AWS は 2 分前、Azure は 30 秒前）ため、その間に終えられる設計にします。長いジョブは [04 章](./04-workers.md) のチェックポイントで備えます。

出典: [Amazon EC2 Auto Scaling lifecycle hooks](https://docs.aws.amazon.com/autoscaling/ec2/userguide/lifecycle-hooks.html)、[Spot Instance interruption notices](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html)、[Azure VM Scale Sets terminate notification](https://learn.microsoft.com/azure/virtual-machine-scale-sets/virtual-machine-scale-sets-terminate-notification)、[Azure Spot Virtual Machines](https://learn.microsoft.com/azure/virtual-machines/spot-vms)

## 5. 基盤ごとのまとめ

| 基盤 | 外すのと合図の順 | LB の待ち | 合図から強制終了までの猶予 |
| --- | --- | --- | --- |
| Kubernetes（Service） | 並行（順序の保証なし） | kube-proxy の更新を待つ仕組みは無い。preStop で待つ | `terminationGracePeriodSeconds`（既定 30 秒、preStop を含む） |
| EKS + ALB（IP モード） | 並行 | ALB の登録解除の遅延 | 同上 |
| ECS + ALB | 外してから合図 | 登録解除の遅延（既定 300 秒） | `stopTimeout`（既定 30 秒、Fargate は最大 120 秒） |
| Azure Container Apps | 基盤の実装次第 | — | `terminationGracePeriodSeconds`（既定 30 秒） |
| VM + オートスケール | フックで制御 | LB の登録解除の遅延 | ライフサイクルフックの待ち時間・systemd の `TimeoutStopSec` |

使っている基盤の値は、[08 章](./08-timeout-budget.md) の予算表に当てはめて確かめます。
