# 対応表と層ごとの切り分け

対象: [01](01-linux-primitives.md)〜[03](03-kubernetes.md) を読んだ人
ゴール: Kubernetes で起きた現象を「どの層の話か」に分けて、その層の道具で確かめられるようになる

## 対応表: Kubernetes の言葉 → コンテナの言葉 → Linux の実体

| Kubernetes | コンテナランタイム | Linux |
| --- | --- | --- |
| Pod | サンドボックス（pause コンテナ）+ コンテナ群 | 共有された network / IPC / UTS namespace と、Pod 単位の cgroup |
| コンテナ（`containers[]`） | OCI コンテナ | namespace・cgroup・差し替えたルートを付けたプロセス |
| `image` | OCI イメージ | overlayfs の lowerdir（読み取り専用の層） |
| `command` / `args` | `config.json` の `process.args` | `execve` されるコマンド。コンテナ内の PID 1 |
| `resources.limits.cpu` | `config.json` の `linux.resources` | cgroup の `cpu.max` |
| `resources.limits.memory` | 同上 | cgroup の `memory.max`、OOM killer |
| `resources.requests.cpu` | 同上 | cgroup の `cpu.weight` |
| Pod の IP | CNI プラグインの呼び出し | network namespace 内の veth（`eth0`） |
| Service（ClusterIP） | ― | iptables / nftables / IPVS の DNAT ルール |
| `volumeMounts` | `config.json` の `mounts` | mount namespace への bind mount |
| `securityContext.capabilities` | `config.json` の `process.capabilities` | capabilities |
| `securityContext.seccompProfile` | `config.json` の `linux.seccomp` | seccomp フィルタ |
| `securityContext.runAsUser` | `config.json` の `process.user` | プロセスの UID |
| `hostNetwork: true` | network namespace を作らない | ホストの network namespace をそのまま使う |
| `kubectl exec` | CRI の Exec | `setns` で既存の namespace に入った新しいプロセス |
| `kubectl logs` | ランタイムが保存したログファイル | PID 1 の標準出力・標準エラー出力（パイプ経由でファイルへ） |
| `terminationGracePeriodSeconds` | StopContainer のタイムアウト | `SIGTERM` → 待つ → `SIGKILL` |

## 現象から層を当てる

| 現象 | 実体のある層 | 見るもの |
| --- | --- | --- |
| `OOMKilled`（終了コード 137） | Linux（cgroup の `memory.max` と OOM killer） | `limits.memory`、アプリのメモリ使用量、ノードの `dmesg` |
| CPU 使用率は低いのに遅い | Linux（`cpu.max` によるスロットリング） | cgroup の `cpu.stat` の `nr_throttled`、`limits.cpu` |
| アプリがホストのコア数・メモリ量を前提に動く | Linux（`/proc` は namespace で分かれない） | 言語ランタイムの cgroup 対応、スレッド数・ヒープの明示指定 |
| `ImagePullBackOff` | ランタイム（イメージの pull） | イメージ名・タグ、レジストリの認証、ノードからレジストリへの疎通 |
| `CrashLoopBackOff` | コンテナ内のプロセスが終了している | `kubectl logs --previous`、終了コード、`command` |
| `ContainerCreating` のまま | ランタイム・CNI・ボリュームのマウント | `kubectl describe pod` の Events |
| `Pending` のまま | Kubernetes（scheduler が置けるノードが無い） | `requests` とノードの空き、taint、nodeSelector |
| `kubectl delete` してもすぐ止まらない | Linux（PID 1 がシグナルを扱っていない） | `SIGTERM` のハンドラ、シェル経由の起動で子に届いていないか |
| Service 名で繋がらない | Kubernetes（Endpoints）→ Linux（転送ルール） | readiness、selector とラベルの一致、`kubectl get endpointslices` |
| Pod を作り直すとファイルが消える | Linux（overlayfs の書き込み層） | ボリュームに置いているか |

考え方: 「Pod の状態がおかしい」は Kubernetes が報告しているだけで、原因は下の層にあることが多い。**Kubernetes の層（あるべき状態と割り当て）→ ランタイムの層（イメージと起動）→ Linux の層（プロセス・cgroup・ネットワーク）** の順に降りていく。

## 手で確かめるコマンド

Linux のノード上（または Linux の VM）で実行する。macOS のターミナルでは動かない（[02-container.md](02-container.md)「macOS・Windows でコンテナが動く理由」）。

```bash
# コンテナはホストから見ればただのプロセス
ps -ef --forest | grep -A3 containerd-shim

# あるプロセスがどの namespace に属しているか
ls -l /proc/<PID>/ns
lsns -p <PID>

# コンテナの namespace に入る（kubectl exec がやっていること）
nsenter --target <PID> --net --pid --mount sh

# プロセスの cgroup と、そこにかかっている制限
cat /proc/<PID>/cgroup
cat /sys/fs/cgroup/<上で出たパス>/memory.max
cat /sys/fs/cgroup/<上で出たパス>/cpu.max
cat /sys/fs/cgroup/<上で出たパス>/cpu.stat      # nr_throttled がスロットリングの回数

# コンテナのルートファイルシステムの重なり
mount | grep overlay

# Kubernetes ノードで、CRI 越しにランタイムを直接見る
crictl pods
crictl ps
crictl inspect <コンテナID>      # PID や cgroup のパスが分かる

# Service の振り分けルール（kube-proxy が iptables モードのとき）
iptables -t nat -L KUBE-SERVICES -n
```

手元で試すなら、[kind](https://kind.sigs.k8s.io/) や [minikube](https://minikube.sigs.k8s.io/docs/) で作ったクラスタのノードに入るのが早い（kind はノード自体がコンテナなので `docker exec -it <ノード名> bash` で入れる）。

## 全体をもう一度、一文ずつ

1. Linux カーネルには、プロセスの「見える範囲（namespace）」「使える量（cgroup）」「できる操作（capabilities など）」を絞る機能がある。
2. それらをまとめて設定し、イメージから展開したファイルシステムの上でプロセスを起動するのがコンテナランタイム。起動されたプロセスがコンテナ。
3. Kubernetes は、多数のマシンにまたがって「どのコンテナを・どこで・何個」を宣言どおりに保つ。各ノードでは kubelet がランタイムを呼び、ランタイムが Linux の機能を設定する。
4. だから Kubernetes のマニフェストの多くの項目は、辿っていくと Linux の1つの機能に行き着く。
