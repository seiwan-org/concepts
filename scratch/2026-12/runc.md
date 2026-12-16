---
author: seiwan
date: 2026-12-12
status: open
---

# runc は何をして、なぜすぐ終了するのか

[knowledge の 02-container.md](../../knowledge/infra/container/linux-container-k8s/02-container.md) では、runc を「`config.json` を読んでプロセスを起動し、自分は終了するコマンド」とだけ書いた。ここではその中身を掘る。知りたいのは次の3つ。

- runc に何を渡すと、何が起きるのか
- `create` と `start` がなぜ分かれているのか
- runc が終了したあと、コンテナは誰が面倒を見るのか

このメモのコマンドは手元でまだ実行していない（Mac では runc は動かないので、Linux の VM が要る）。仕様と runc のドキュメントから書いた内容で、実機での確認は「確かめたいこと」に残す。

## runc とは

- OCI ランタイム仕様（runtime-spec）の参照実装。Go で書かれた CLI。
- もとは Docker の中の libcontainer。2015年に Docker が OCI へ寄贈して、独立したコマンドになった。
- **デーモンではない。** 呼ばれるたびに起動して、仕事が済んだら終了する。常駐するのは上の層（containerd と containerd-shim）。
- イメージの取得・展開、ネットワークの設定はしない。それは containerd や CNI プラグインの仕事。

## 入力: バンドル

runc が受け取るのは「バンドル」と呼ぶディレクトリ1つ。

```text
bundle/
├── config.json   # 何をどう起動するか
└── rootfs/       # コンテナのルートファイルシステム（展開済み）
```

`config.json` の主な項目:

| 項目 | 内容 |
| --- | --- |
| `process` | 実行するコマンド（`args`）、環境変数、作業ディレクトリ、ユーザー、capability |
| `root` | rootfs のパス、読み取り専用にするか |
| `mounts` | `/proc`・`/dev`・`/sys` などのマウント |
| `linux.namespaces` | 作る namespace（pid・network・mount・ipc・uts・user・cgroup）。`path` を書くと、新しく作らず既存の namespace に入る |
| `linux.resources` | cgroup の制限（メモリ・CPU など） |
| `linux.seccomp` | 許可・拒否するシステムコール |
| `hooks` | ライフサイクルの途中で実行する外部コマンド |

`docker run` の `--memory` や `--cap-add` などのオプションは、最終的にこの `config.json` の項目になる。

## 手で動かす手順

Linux 上で、root で実行する想定。

```sh
mkdir -p bundle/rootfs
docker export "$(docker create busybox)" | tar -C bundle/rootfs -xf -
cd bundle
runc spec              # config.json のひな形を作る（既定のコマンドは sh）
sudo runc run demo     # create + start を一度に行う
```

別の端末から:

```sh
sudo runc list         # コンテナの一覧
sudo runc state demo   # 状態（status・pid・bundle）を JSON で表示
sudo runc exec demo ps # 動いているコンテナの中で別のプロセスを実行
sudo runc kill demo KILL
sudo runc delete demo
```

## create と start が分かれている理由

OCI 仕様では、コンテナの状態は `creating` → `created` → `running` → `stopped` と進む。

- `runc create`: namespace・cgroup・rootfs を用意し、**ユーザーのコマンドを実行する直前で止める**（状態は `created`）。
- `runc start`: 止めてあったところから、ユーザーのコマンドを実行する（状態は `running`）。

分かれているのは、**その間に上の層が準備を挟めるようにするため**。`created` の時点で network namespace はもうあるので、そこへネットワークを設定してからアプリを起動できる。アプリは、起動した瞬間からネットワークが使える。

`runc run` は、この2つを続けて行うだけの近道。

## 内部の流れ

```mermaid
sequenceDiagram
    participant shim as containerd-shim
    participant runc as runc create / start
    participant init as runc init
    participant app as アプリのプロセス

    shim->>runc: runc create
    runc->>init: 自分自身を子プロセスとして起動
    init->>init: namespace に入る・rootfs を切り替える・<br>capability と seccomp を設定
    init->>init: exec.fifo を開いて待つ
    runc-->>shim: 終了（状態は created）
    shim->>runc: runc start
    runc->>init: exec.fifo の反対側を開く
    init->>app: execve でアプリに置き換わる
    runc-->>shim: 終了（状態は running）
```

ポイント:

- **`runc init` という隠しコマンドがある。** `runc create` は自分自身（`/proc/self/exe`）を `init` 引数付きで子プロセスとして起動する。この子が namespace の中に入り、最後に `execve` でアプリに置き換わる。だから、コンテナの PID 1 は「もとは runc init だったプロセス」。
- **namespace に入る部分は C で書かれている（nsexec）。** Go のランタイムは起動時点でマルチスレッドになる。一方、user namespace や mount namespace への移動は、スレッドが1つのプロセスでしか安全に行えない。そこで、Go のランタイムが動き出す前に走る C のコードで `clone` と `setns` を済ませる。
- **「直前で止める」の実体は FIFO。** `runc init` は準備を終えると、状態ディレクトリの `exec.fifo` を開こうとしてブロックする。`runc start` が反対側を開くとブロックが解け、`execve` に進む。
- **状態はファイルに置く。** runc はデーモンではないので、`create` と `start` のあいだの状態をメモリに持てない。`/run/runc/{コンテナID}/state.json` に書き、次に呼ばれたコマンドがそれを読む（`--root` で場所を変えられる。containerd 経由のときは `/run/containerd/runc/` の下）。

## runc が終了したあと

- `runc create` は、`runc init` を残して終了する。親を失った `runc init`（のちのアプリ）は、通常なら PID 1 に引き取られる。
- containerd-shim は自分を subreaper（`PR_SET_CHILD_SUBREAPER`）にしてあるので、**shim が親として引き取る**。これで shim がアプリの終了コードを受け取れる。
- shim はアプリの PID を、runc の `--pid-file` で書かせたファイルから知る。
- 端末（pty）が要るときは、runc がコンテナの中で pty を作り、`--console-socket` で渡された Unix ソケットを通して shim へファイルディスクリプタを渡す。

runc を常駐させないので、runc を入れ替えても、動いているコンテナには影響しない。

## そのほか

- **cgroup のドライバ**: runc が cgroupfs を直接書く方式と、systemd に頼んで作らせる方式（`--systemd-cgroup`）がある。systemd が動いているホストでは後者に揃えるのが普通（kubelet と containerd の設定を合わせる話は、これ）。
- **rootless**: user namespace を使い、root 権限なしでコンテナを起動できる。cgroup の制限やネットワークには制約がある。
- **ほかの OCI ランタイム**: crun（C 製。起動が速く、メモリが少ない）、youki（Rust 製）、gVisor の runsc（ユーザー空間のカーネルでシステムコールを受ける）、Kata Containers（軽量 VM の中で動かす）。入力が同じバンドルなので、containerd の設定で差し替えられる。
- **脆弱性の例**: runc はホストの root で動き、コンテナの中へ入っていくので、ここに穴があるとコンテナからホストへ抜けられる。
  - CVE-2019-5736: コンテナの中から `/proc/self/exe` を通して、ホストの runc バイナリを書き換えられた。
  - CVE-2024-21626: ホスト側のファイルディスクリプタがコンテナのプロセスに漏れ、ホストのファイルシステムへ届いた（1.1.12 で修正）。

## 確かめたいこと

- Linux の VM で「手で動かす手順」を実際に流す。`runc create` のあと `ps` で `runc init` が待っているのを見る。
- `created` の状態で `/run/runc/demo/` の中身（`state.json`・`exec.fifo`）を見る。
- `runc spec --rootless` で作った `config.json` と、通常のものとの差分を見る。
- `runc` を `strace -f` で追い、`unshare`・`pivot_root`・`execve` の順を確かめる。

## 出典

- runc のリポジトリ: <https://github.com/opencontainers/runc>
- OCI runtime-spec（バンドル・`config.json`・ライフサイクル）: <https://github.com/opencontainers/runtime-spec/blob/main/spec.md>
- nsexec の説明: <https://github.com/opencontainers/runc/blob/main/libcontainer/nsenter/README.md>
- 端末の扱い（`--console-socket`）: <https://github.com/opencontainers/runc/blob/main/docs/terminals.md>
- CVE-2019-5736: <https://nvd.nist.gov/vuln/detail/CVE-2019-5736>
- CVE-2024-21626: <https://nvd.nist.gov/vuln/detail/CVE-2024-21626>
