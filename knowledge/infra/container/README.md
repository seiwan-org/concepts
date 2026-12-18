# infra/container

[インフラ](../README.md)の単元「コンテナ」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [linux-container-k8s](linux-container-k8s/README.md) | Linux・コンテナ・Kubernetes の繋がり（namespace・cgroup・OCI ランタイム・CRI・Pod とリソース制限の実体） | `concepts/linux/isolation/namespace`・`concepts/linux/isolation/cgroup` |
| 2 | [ecs-task](ecs-task/README.md) | Amazon ECS のタスク（タスク定義・サービスとクラスタとの関係・起動タイプ・ライフサイクル・ネットワーク・IAM ロール） | — |
<!-- topics:end -->
