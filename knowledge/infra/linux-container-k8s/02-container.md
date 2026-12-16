# コンテナの正体 ― イメージとランタイムの階層

対象: `docker run` は使えるが、Docker・containerd・runc の関係が曖昧な人
ゴール: 「イメージからコンテナが起動するまで」に、どの道具が何を担当するかを説明できるようになる

## コンテナを手で作るとこうなる

[01-linux-primitives.md](01-linux-primitives.md) の機能だけで、コンテナに近いものは作れる。Linux マシンで root として次を実行する。

```bash
# 1. ルートファイルシステムを用意する（Alpine のファイル一式を展開）
mkdir -p /tmp/rootfs
docker export "$(docker create alpine)" | tar -x -C /tmp/rootfs

# 2. cgroup を作ってメモリを 100MiB に制限し、今のシェルを入れる
mkdir /sys/fs/cgroup/demo
echo 100M > /sys/fs/cgroup/demo/memory.max
echo $$ > /sys/fs/cgroup/demo/cgroup.procs

# 3. namespace を新しく作り、ルートを差し替えてシェルを起動する
unshare --pid --mount --net --uts --ipc --fork \
  chroot /tmp/rootfs /bin/sh -c 'mount -t proc proc /proc && hostname demo && exec sh'
```

中で `ps` を打つと自分が PID 1 に見え、`ip addr` には `lo` しか無く、`/` は Alpine になっている。コンテナランタイムがやっているのは、本質的にはこれを安全に・抜けなく・仕様どおりに行うこと（実際は `chroot` ではなく `pivot_root` を使い、capabilities や seccomp も設定する）。

## 標準仕様: OCI

「イメージの形式」と「コンテナの起動のしかた」は OCI（Open Container Initiative）が標準化している。これがあるので、Docker で作ったイメージを Kubernetes（containerd）でそのまま動かせる。

| 仕様 | 決めていること |
| --- | --- |
| [Image Spec](https://github.com/opencontainers/image-spec/blob/main/spec.md) | イメージの中身。レイヤー（ファイルの差分の tar）・設定（既定のコマンド・環境変数など）・それらを指すマニフェスト |
| [Distribution Spec](https://github.com/opencontainers/distribution-spec/blob/main/spec.md) | レジストリとの push / pull の API |
| [Runtime Spec](https://github.com/opencontainers/runtime-spec/blob/main/spec.md) | コンテナの起動のしかた。ルートファイルシステムのディレクトリと `config.json`（namespace・cgroup・マウント・capabilities などの指定）を受け取って起動する |

### イメージとコンテナの関係

- **イメージ** = ルートファイルシステムのレイヤー群 + 起動時の既定値。**読み取り専用のファイルの束**で、動いてはいない。
- **コンテナ** = イメージのレイヤーを overlayfs で重ね、書き込み層を1枚足し、その上でプロセスを起動したもの。

イメージに OS のカーネルは入っていない。`ubuntu` イメージに入っているのは Ubuntu のユーザーランドだけで、カーネルは常にホストのものを使う。

## ランタイムの階層

「コンテナランタイム」と呼ばれるものは2層に分かれる。

| 層 | 代表 | 担当 |
| --- | --- | --- |
| 高レベルランタイム | containerd、CRI-O | イメージの pull と展開、overlayfs の準備、コンテナの一覧・ログ・ライフサイクルの管理。常駐するデーモン |
| 低レベルランタイム（OCI ランタイム） | runc、crun | `config.json` を読んで namespace・cgroup などを設定し、プロセスを起動する。起動したら自分は終了するコマンド |

`docker run nginx` を実行したときの流れ:

```mermaid
sequenceDiagram
    participant cli as docker CLI
    participant dockerd as dockerd
    participant ctrd as containerd
    participant shim as containerd-shim
    participant runc as runc
    participant app as nginx プロセス

    cli->>dockerd: コンテナを作って起動して（REST API）
    dockerd->>ctrd: イメージの pull と起動を依頼（gRPC）
    ctrd->>ctrd: レイヤーを展開し overlayfs を用意、config.json を生成
    ctrd->>shim: shim を起動
    shim->>runc: runc create / start
    runc->>app: namespace・cgroup・pivot_root を設定して exec
    runc-->>shim: 終了（役目は起動まで）
    shim-->>ctrd: 終了コード・標準出力を中継し続ける
```

- **runc は起動したら居なくなる。** 動いているコンテナの親は `containerd-shim`。shim がコンテナごとに居るので、containerd を再起動してもコンテナは止まらない。
- **Docker は containerd の上に載った開発者向けの道具。** ビルド（`docker build`）・CLI・compose・ネットワークやボリュームの管理を足している。
- **Kubernetes は dockerd を通らず、containerd を直接呼ぶ**（[03-kubernetes.md](03-kubernetes.md)）。Kubernetes 1.24 で Docker Engine 向けの組み込みアダプタ（dockershim）が削除されたのは「Docker で作ったイメージが動かなくなった」のではなく、この経路から dockerd が外れたということ。出典: [Dockershim Removal FAQ](https://kubernetes.io/blog/2022/02/17/dockershim-faq/)

## コンテナのネットワークの実体

network namespace を分けた直後のコンテナには `lo` しか無い。外と通信できるようにするには、次の Linux の機能を組み合わせる。

| 部品 | 役割 |
| --- | --- |
| veth ペア | 両端が繋がった仮想 LAN ケーブル。片方をコンテナの network namespace に入れて `eth0` にし、もう片方をホスト側に残す |
| bridge（`docker0` など） | ホスト内の仮想スイッチ。各コンテナの veth のホスト側を繋ぐ |
| iptables / nftables の NAT | コンテナから外へ出るときの送信元アドレス変換と、`-p 8080:80` のようなポート転送 |

Kubernetes のネットワーク（CNI プラグイン・Service）も、材料はこれと同じ。

## macOS・Windows でコンテナが動く理由

コンテナは Linux カーネルの機能なので、macOS や Windows のカーネルの上では Linux コンテナを直接動かせない。Docker Desktop などは**裏で Linux の VM を1台起動し、その中でコンテナを動かしている**。Mac でホストとコンテナ間のファイル共有が遅い・`localhost` の扱いが Linux と違う、といった差はこの VM の層から来る。

## まとめ

- イメージは OCI 仕様のファイルの束、コンテナはそれを元に起動したプロセス。
- containerd がイメージと管理を、runc が「Linux の機能を設定して起動」を担当する。
- ここまでは「1台のマシンでコンテナを動かす」話。複数台で・落ちたら戻し・数を保つのが Kubernetes。→ [03-kubernetes.md](03-kubernetes.md)
