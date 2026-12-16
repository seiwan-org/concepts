# Kubernetes がランタイムと Linux をどう使うか

対象: Deployment や Pod のマニフェストは書けるが、ノードの上で何が起きているかは追えない人
ゴール: `kubectl apply` から Linux プロセスが起動するまでを辿れ、Pod・`resources`・Service が Linux のどの機能になるかを説明できるようになる

## Kubernetes が足すもの

コンテナランタイムは「このマシンでこのコンテナを起動して」に応えるだけで、次のことはしない。

- どのマシンで動かすかを決める
- 落ちたら起動し直す、数を保つ
- マシンをまたいでコンテナ同士を通信させる
- 設定・秘密情報・ストレージを配る

Kubernetes はこれらを担当する。逆に言うと、**Kubernetes 自身はコンテナを起動しない**。「あるべき状態」を保存して比べ続け、実際の起動は各ノードのランタイムに頼む。

| コンポーネント | 居る場所 | 役割 |
| --- | --- | --- |
| kube-apiserver + etcd | コントロールプレーン | あるべき状態（マニフェスト）と現在の状態を保存する。全員がここを読み書きする |
| controller-manager | コントロールプレーン | 「Deployment が3個と言っているのに Pod が2個」のような差を見つけて埋める |
| scheduler | コントロールプレーン | ノードが未定の Pod に、動かすノードを割り当てる |
| kubelet | 各ノード | 自分のノードに割り当てられた Pod を、ランタイムを呼んで実現する。**Kubernetes と Linux の接点** |
| kube-proxy | 各ノード | Service の仮想 IP 宛の通信を Pod へ振り分けるルールを、ノードのカーネルに書く |
| コンテナランタイム | 各ノード | containerd など。[02-container.md](02-container.md) で見たもの |

## `kubectl apply` からプロセス起動まで

```mermaid
sequenceDiagram
    participant user as kubectl
    participant api as kube-apiserver
    participant ctrl as controller-manager
    participant sched as scheduler
    participant kubelet as kubelet（ノード）
    participant ctrd as containerd
    participant linux as Linux カーネル

    user->>api: Deployment を登録
    ctrl->>api: ReplicaSet と Pod を作成（ノード未定）
    sched->>api: Pod にノードを割り当て
    kubelet->>api: 自分のノードの Pod を監視して検知
    kubelet->>ctrd: RunPodSandbox（CRI）
    ctrd->>linux: pause コンテナを起動し、network namespace を作る
    ctrd->>linux: CNI プラグインを呼び、veth と IP を設定
    kubelet->>ctrd: PullImage / CreateContainer / StartContainer（CRI）
    ctrd->>linux: runc 経由でアプリのプロセスを起動
    kubelet->>api: Pod の状態（Running など）を報告
```

kubelet とランタイムの間のインターフェースが **CRI（Container Runtime Interface）**。gRPC の API で、これに対応していれば containerd でも CRI-O でも差し替えられる。出典: [Container Runtime Interface (CRI)](https://kubernetes.io/docs/concepts/architecture/cri/)

## Pod = namespace の一部を共有するコンテナの組

[01-linux-primitives.md](01-linux-primitives.md) で見たとおり、namespace は種類ごとに共有・分離を選べる。Pod はこの性質をそのまま使った単位。

| namespace | Pod 内のコンテナ間 | 結果 |
| --- | --- | --- |
| Network | **共有** | 同じ IP アドレスを持ち、`localhost` で互いに通信できる。ポートは取り合いになる |
| IPC・UTS | **共有** | 共有メモリを使える。ホスト名が同じ |
| Mount | 分離 | ファイルシステムはコンテナごと。共有したいディレクトリは `volumes` を両方にマウントする |
| PID | 既定は分離 | `shareProcessNamespace: true` で共有にできる |

共有する namespace を持ち続けるために、Pod ごとに **pause コンテナ**（何もせず待つだけの小さなプロセス）が最初に起動される。アプリのコンテナは pause の network namespace に `setns` で参加する。アプリのコンテナが再起動しても Pod の IP が変わらないのは、namespace の持ち主が pause だから。

サイドカー（ログ転送・プロキシ）が `localhost` でアプリと話せるのも、この共有による。出典: [Pods](https://kubernetes.io/docs/concepts/workloads/pods/)

## `resources` = cgroup の設定

マニフェストの `resources` は、kubelet とランタイムが cgroup のファイルへ変換する。

```yaml
resources:
  requests: { cpu: 250m, memory: 256Mi }
  limits:   { cpu: 500m, memory: 512Mi }
```

| 項目 | 使われる場所 | Linux での実体（cgroup v2） | 超えたとき |
| --- | --- | --- | --- |
| `requests.cpu` | scheduler の配置判断 + cgroup | `cpu.weight`（取り合い時の配分） | 上限ではない。空いていれば超えて使える |
| `limits.cpu` | cgroup | `cpu.max`（例: `50000 100000`） | スロットリングされて遅くなる |
| `requests.memory` | scheduler の配置判断、OOM 時の優先度 | 既定では cgroup の制限にならない | ― |
| `limits.memory` | cgroup | `memory.max` | コンテナ内のプロセスが OOM kill される（`OOMKilled`、終了コード 137） |

- `OOMKilled` は Kubernetes が殺しているのではなく、**Linux カーネルの OOM killer が cgroup の上限に従って殺した**ものを kubelet が報告している。
- ノード全体のメモリが足りなくなったときは、カーネルは `oom_score_adj` の大きいプロセスから殺す。kubelet は QoS クラス（`requests` と `limits` の関係で決まる Guaranteed / Burstable / BestEffort）に応じてこの値を設定しているので、BestEffort の Pod から先に犠牲になる。
- cgroup は Pod 単位の階層の下にコンテナ単位の階層が作られる（`kubepods.slice` 以下）。

出典: [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)、[About cgroup v2](https://kubernetes.io/docs/concepts/architecture/cgroups/)、[Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)

## ネットワーク = network namespace + veth + カーネルの転送ルール

### Pod 間の通信: CNI

Kubernetes は「すべての Pod が固有の IP を持ち、NAT なしで互いに通信できる」ことだけを要求し、実現方法は **CNI プラグイン**（Calico・Cilium・Flannel・AWS VPC CNI など）に任せる。プラグインは Pod の作成時にランタイムから呼ばれ、次を行う。

1. veth ペアを作り、片方を Pod の network namespace に入れて `eth0` にする
2. Pod に IP アドレスを割り当てる
3. ノードをまたぐ経路を用意する（オーバーレイ、ルーティング、クラウドの VPC の IP を直接使う、など。ここがプラグインごとに違う）

材料は [02-container.md](02-container.md)「コンテナのネットワークの実体」と同じ。出典: [Cluster Networking](https://kubernetes.io/docs/concepts/cluster-administration/networking/)

### Service: カーネルに書かれた振り分けルール

Service の ClusterIP は、どのインターフェースにも付いていない**仮想の IP**。その IP で待ち受けているプロセスは無い。kube-proxy が各ノードのカーネルに「ClusterIP 宛のパケットは、宛先を Pod の IP のどれかに書き換える（DNAT）」というルールを書き、カーネルがパケットを転送している。

- ルールを書く方式は iptables・IPVS・nftables から選ぶ。Cilium のように eBPF で kube-proxy ごと置き換える構成もある。
- kube-proxy という名前だが、通信はここを通らない。kube-proxy はルールを書くだけで、転送するのはカーネル。

出典: [Virtual IPs and Service Proxies](https://kubernetes.io/docs/reference/networking/virtual-ips/)

## ストレージ・設定 = mount namespace へのマウント

| マニフェスト | ノードの上で起きること |
| --- | --- |
| `emptyDir` | ノード上にディレクトリを作り、Pod 内の各コンテナへ bind mount する。Pod を消すと消える |
| `configMap` / `secret` のボリューム | kubelet が中身をノード上のファイルに書き出し（Secret は tmpfs）、コンテナへマウントする |
| `persistentVolumeClaim` | CSI ドライバが外部ストレージ（EBS など）をノードにアタッチしてマウントし、それをコンテナへ bind mount する |

どれも最終的には「コンテナの mount namespace に、ホスト側のディレクトリをマウントする」で、コンテナの書き込み層（overlayfs の upperdir）の外にデータを置く仕組み。

## ライフサイクルとセキュリティ

- **probe**: kubelet が定期的に HTTP リクエストを送る・TCP 接続する・コンテナの namespace に入ってコマンドを実行する。失敗が続くと再起動（liveness）や Service からの除外（readiness）を行う。
- **Pod の終了**: kubelet がランタイム経由で、各コンテナの PID 1 に `SIGTERM` を送り、`terminationGracePeriodSeconds` を過ぎたら `SIGKILL` を送る。詳しくは [graceful shutdown: Kubernetes](../../../backend/lifecycle/graceful-shutdown/06-kubernetes.md)。
- **`securityContext`**: `runAsUser`・`capabilities`・`seccompProfile`・`privileged`・`readOnlyRootFilesystem` は、[01-linux-primitives.md](01-linux-primitives.md)「できる操作を絞る」の機能の設定そのもの。出典: [Configure a Security Context](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/)

## まとめ

- Kubernetes は「あるべき状態」を保ち続ける制御の仕組みで、コンテナの起動は kubelet → CRI → containerd → runc → Linux カーネルへ降りていく。
- Pod は namespace の共有、`resources` は cgroup、Service はカーネルの転送ルール、ボリュームはマウント。
- 対応を一覧にしたものと、切り分けへの使い方は [04-mapping.md](04-mapping.md)。
