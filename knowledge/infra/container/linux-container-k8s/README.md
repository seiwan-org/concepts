---
authors: [seiwan]
created: 2026-12-12
updated: 2026-12-12
---

# Linux・コンテナ・Kubernetes の繋がり

Linux カーネルの機能、コンテナ、Kubernetes を「下の層が何を提供し、上の層がそれをどう使うか」で一本に繋げる。個々の使い方ではなく、3つの関係を学ぶトピック。

## 一言でいうと

- **コンテナ** = Linux カーネルの機能（namespace・cgroup など）で「見える範囲」と「使える量」を絞った、**ただの Linux プロセス**
- **コンテナランタイム** = イメージを展開し、その絞り込みを設定してプロセスを起動する道具
- **Kubernetes** = 「どのマシンで・何個・どんな設定でコンテナを動かすか」を宣言どおりに保ち続ける仕組み。実際の起動は各マシンのランタイムと Linux カーネルに任せる

```mermaid
flowchart TB
    subgraph k8s["Kubernetes（何を・どこで・何個）"]
        api["kube-apiserver<br>あるべき状態を保存"]
        kubelet["kubelet<br>各ノードで Pod を実現"]
    end
    subgraph rt["コンテナランタイム（どう起動するか）"]
        containerd["containerd / CRI-O<br>イメージ取得・コンテナ管理"]
        runc["runc<br>プロセスを1つ起動して終了"]
    end
    subgraph kernel["Linux カーネル（隔離と制限の実体）"]
        ns["namespace<br>見える範囲"]
        cg["cgroup<br>使える量"]
        fs["overlayfs<br>ファイルシステム"]
        sec["capabilities / seccomp<br>できる操作"]
    end

    api -->|"Pod の割り当てを通知"| kubelet
    kubelet -->|"CRI（gRPC）"| containerd
    containerd -->|"OCI ランタイム仕様"| runc
    runc -->|"システムコール"| ns
    runc --> cg
    runc --> fs
    runc --> sec
```

## 読む順番

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | [01-linux-primitives.md](01-linux-primitives.md) | コンテナの材料になる Linux の機能（namespace・cgroup・overlayfs・capabilities） |
| 2 | [02-container.md](02-container.md) | コンテナの正体。イメージ、OCI 仕様、ランタイムの階層（Docker・containerd・runc） |
| 3 | [03-kubernetes.md](03-kubernetes.md) | Kubernetes がランタイムと Linux をどう使うか（Pod・リソース制限・ネットワーク・ストレージ） |
| 4 | [04-mapping.md](04-mapping.md) | マニフェストの項目と Linux の機能の対応表、トラブルを層で切り分ける方法、手で確かめるコマンド |

## 前提

- 2026 年時点の Linux（cgroup v2）と Kubernetes（containerd をランタイムにした構成）を前提にする。
- Windows コンテナ、VM ベースのランタイム（Kata Containers・gVisor・Firecracker）は扱わない。これらは「コンテナ = ホストのカーネルを共有するプロセス」という前提を変える別の方式。
- 関連トピック: [ECS タスク](../ecs-task/README.md)（Pod に相当する ECS の単位）、[graceful shutdown](../../../backend/lifecycle/graceful-shutdown/README.md)（シグナルと Pod の終了）
