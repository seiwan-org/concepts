# コンテナの材料になる Linux の機能

対象: Docker や Kubernetes を使ったことはあるが、中で何が起きているかは説明できない人
ゴール: 「コンテナはカーネルのどの機能で作られているか」を、機能ごとの役割つきで説明できるようになる

## 出発点: Linux に「コンテナ」という機能は無い

Linux カーネルには「コンテナ」という名前のオブジェクトは無い。あるのは**プロセス**と、プロセスに付けられる次の属性だけ。

| 機能 | プロセスに対して決めること | 例え |
| --- | --- | --- |
| namespace | 何が**見えるか** | 部屋の壁 |
| cgroup | どれだけ**使えるか** | 電気・水道の契約容量 |
| ルートファイルシステムの差し替え（overlayfs + `pivot_root`） | どの**ファイル**が見えるか | 部屋の家具一式 |
| capabilities・seccomp・LSM | 何が**できるか** | 持たされている鍵 |

これらを全部まとめて1つのプロセスに設定したものを、慣習で「コンテナ」と呼んでいる。だからホストで `ps` を打てばコンテナの中のプロセスは普通に見えるし、カーネルはホストと共有される（コンテナの中で `uname -r` を打つとホストのカーネルのバージョンが出る）。

## namespace: 見える範囲を分ける

namespace は、あるグローバルな資源を「その namespace に属するプロセスにだけ、自分専用の資源に見える」ようにする仕組み。種類ごとに独立して分けられる。

| namespace | 分けるもの | コンテナでの効果 |
| --- | --- | --- |
| PID | プロセス ID の番号空間 | コンテナ内の最初のプロセスが PID 1 に見える。ほかのコンテナのプロセスが見えない |
| Network | ネットワークインターフェース・ルーティング表・ポート・iptables | コンテナごとに `eth0` と IP アドレスを持てる。同じ 80 番ポートを別々に使える |
| Mount | マウントポイントの一覧 | コンテナごとに別のルートファイルシステムを見せられる |
| UTS | ホスト名 | コンテナごとにホスト名を持てる |
| IPC | System V IPC・POSIX メッセージキュー | 共有メモリがコンテナをまたがない |
| User | UID / GID の対応 | コンテナ内の root（UID 0）を、ホストでは一般ユーザーに対応させられる |
| Cgroup | cgroup の階層の見え方 | コンテナから自分の cgroup がルートに見える |
| Time | 起動からの経過時間などの時計 | コンテナではあまり使われない |

出典: [namespaces(7)](https://man7.org/linux/man-pages/man7/namespaces.7.html)

大事な性質が2つある。

- **種類ごとに別々に共有・分離を選べる。** 「ネットワークだけ共有して、ファイルシステムは分ける」ができる。Kubernetes の Pod はこの性質で作られている（[03-kubernetes.md](03-kubernetes.md)）。
- **namespace はプロセスが作って、プロセスが入る。** 作るのは `clone(2)` / `unshare(2)`、既にあるものに入るのは `setns(2)`。`docker exec` や `kubectl exec` は、`setns` で既存のコンテナの namespace に入った新しいプロセスを起動している。

### PID 1 になるということ

PID namespace の最初のプロセスは、その namespace の PID 1（init）として扱われる。PID 1 には特別な扱いがある。

- ハンドラを登録していないシグナルは、PID 1 には届いても無視される（`SIGTERM` を送っても終了しない）。
- PID 1 が終了すると、その namespace の全プロセスが `SIGKILL` される。＝「コンテナのメインプロセスが終わるとコンテナが終わる」の実体。

アプリが `SIGTERM` を扱わないとコンテナが止まらない、という話はここから来る。詳しくは [graceful shutdown: シグナル](../../../backend/lifecycle/graceful-shutdown/02-signals.md)。

出典: [pid_namespaces(7)](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html)

## cgroup: 使える量を制限する

cgroup（control group）は、プロセスをグループにまとめ、グループ単位で資源の使用量を**制限・計測**する仕組み。namespace が「見え方」だけを変えるのに対し、cgroup は実際の割り当てを決める。

cgroup は `/sys/fs/cgroup` にマウントされたファイルシステムとして操作する。ディレクトリを作るとグループができ、ファイルに値を書くと制限がかかる（cgroup v2 の場合）。

| ファイル | 意味 | 超えたとき |
| --- | --- | --- |
| `cpu.max` | 一定周期のうち CPU を使える時間の上限（例: `50000 100000` = 100ms のうち 50ms = 0.5 コア） | 次の周期まで止められる（スロットリング）。**殺されはしない** |
| `cpu.weight` | CPU が取り合いになったときの配分の重み | 上限ではない。空いていればいくらでも使える |
| `memory.max` | メモリ使用量の上限 | 回収できなければ、グループ内のプロセスが **OOM killer に殺される** |
| `pids.max` | プロセス数の上限 | `fork` が失敗する |
| `cgroup.procs` | このグループに属するプロセスの PID | （ここに PID を書くとグループに入る） |

出典: [Control Group v2（kernel.org）](https://docs.kernel.org/admin-guide/cgroup-v2.html)

CPU は「待たせられる」資源なので超えても遅くなるだけだが、メモリは「待たせられない」資源なので超えるとプロセスが殺される。この違いは Kubernetes の `limits` の挙動にそのまま現れる。

### namespace と cgroup は別物

よくある誤解に「コンテナの中で `free` や `nproc` を打てば制限後の値が出る」がある。`/proc/meminfo` などは namespace で分けられていないので、**ホスト全体の値が見える**。メモリ 512MiB に制限したコンテナでも、中からはホストの 64GiB が見える。

このため、言語ランタイムは cgroup のファイルを自分で読んでヒープサイズやスレッド数を決めている（JVM・Go・.NET などが対応済み）。古いランタイムや自前でコア数を数えるプログラムは、ホストの値を信じて資源を使いすぎることがある。

## ファイルシステム: イメージの層を重ねて、ルートを差し替える

コンテナが「Ubuntu に見える」「Alpine に見える」のは、ルートファイルシステム（`/`）を差し替えているから。カーネルは共有したまま、ユーザーランド（`/bin`・`/lib`・`/etc` など）だけが別物になる。

1. **overlayfs** で、読み取り専用の層（イメージのレイヤー）を重ね、一番上に書き込み用の層を1枚載せて、1つのディレクトリに見せる。
2. 新しい mount namespace の中で **`pivot_root(2)`** を呼び、そのディレクトリを `/` にする。

```text
コンテナから見える /        ← merged（重ねた結果）
├─ upperdir（書き込み層）    コンテナごとに1枚。コンテナを消すと消える
└─ lowerdir（読み取り専用）  イメージのレイヤー。同じイメージのコンテナで共有
     ├─ レイヤー3: アプリのコード
     ├─ レイヤー2: 依存ライブラリ
     └─ レイヤー1: ベース OS のファイル
```

- 下の層のファイルを書き換えると、上の層にコピーしてから書く（copy-on-write）。下の層は変わらない。
- 「コンテナを消すとデータが消える」のは upperdir が消えるから。残したいデータはボリューム（ホストや外部ストレージのディレクトリを、コンテナの mount namespace にマウントしたもの）に置く。

出典: [Overlay Filesystem（kernel.org）](https://docs.kernel.org/filesystems/overlayfs.html)

## capabilities・seccomp・LSM: できる操作を絞る

namespace と cgroup だけでは、コンテナ内の root がカーネルに対して危険な操作（カーネルモジュールのロード、時刻の変更、デバイスの直接操作など）をするのを止められない。そこで次の3つを重ねる。

| 機能 | 絞るもの |
| --- | --- |
| capabilities | root の特権を細かい単位（`CAP_NET_ADMIN`・`CAP_SYS_ADMIN` など）に分け、必要なものだけ持たせる |
| seccomp | 呼べるシステムコールをフィルタする |
| LSM（AppArmor・SELinux） | ファイルやネットワークへのアクセスをポリシーで制限する |

`docker run --privileged` はこれらをほぼ外すオプションで、コンテナ内の root がホストの root に近くなる。

出典: [capabilities(7)](https://man7.org/linux/man-pages/man7/capabilities.7.html)、[seccomp(2)](https://man7.org/linux/man-pages/man2/seccomp.2.html)

## まとめ

- コンテナは「namespace・cgroup・差し替えたルートファイルシステム・絞った権限」を付けた Linux プロセス。
- カーネルは共有する。だから起動が速く軽いが、隔離は VM より弱い。
- これらを毎回手で設定するのは大変なので、まとめてやってくれる道具がコンテナランタイム。→ [02-container.md](02-container.md)
