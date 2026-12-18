# 終了と回収 ― 状態遷移・ゾンビと孤児・PID 1 の役目

対象: [02 fork と exec](./02-fork-exec.md) を読んだ人
ゴール: `ps` の STAT 列（R / S / D / Z など）の意味を言える。ゾンビと孤児がどう生まれ、誰が片付けるかを説明できる。コンテナの PID 1 に tini などの init を置く理由を説明できる

---

## 1. プロセスの状態

プロセスは生まれてから消えるまで、いくつかの状態を行き来します。`ps` の `STAT` 列や `/proc/{PID}/status` の `State` 行で見えます（[ps(1)](https://man7.org/linux/man-pages/man1/ps.1.html) の PROCESS STATE CODES）。

| 記号 | 名前 | 意味 |
| --- | --- | --- |
| R | running / runnable | CPU で実行中、または実行待ちの列に並んでいる |
| S | interruptible sleep | 何か（入力・タイマー・ロックなど）を待って眠っている。シグナルで起こせる |
| D | uninterruptible sleep | 主にディスクなどの I/O の完了を待って眠っている。シグナルでも起きない |
| T / t | stopped / tracing stop | `SIGSTOP` や Ctrl+Z で止められている / デバッガに止められている |
| Z | zombie | 終了したが、親がまだ回収していない |
| I | idle | 仕事の無いカーネルスレッド |

```mermaid
flowchart LR
    start(("生まれる")) -->|fork| R
    R["R<br>実行中・実行待ち"]
    S["S<br>眠っている（起こせる）"]
    D["D<br>I/O 待ち（起こせない）"]
    T["T<br>止められている"]
    Z["Z<br>ゾンビ"]
    gone(("消える"))
    R -->|"待つ"| S
    S -->|"来た・シグナル"| R
    R -->|"I/O を待つ"| D
    D -->|"I/O 完了"| R
    R -->|"SIGSTOP"| T
    T -->|"SIGCONT"| R
    R -->|"exit"| Z
    Z -->|"親が wait"| gone
```

- 多くのプロセスは、ほとんどの時間を S で過ごします。サーバーはリクエストが来るまで S です。
- **D は kill -9 でも消えません**。シグナルは D から起きたときにしか処理されないからです。NFS が応答しないときなどに D のプロセスが溜まります。
- load average は R と D の数を数えています（[スケジューラ](../scheduler/README.md)）。I/O 待ちが多いと、CPU が暇でも load average が上がるのはこのためです。

## 2. 終了: exit から回収まで

プロセスの終わり方は2つです。

- 自分で終わる: `exit()` を呼ぶ（`main` から return すると呼ばれる）。終了コード 0〜255 を残す。
- シグナルで終わらされる: `SIGTERM`・`SIGKILL`・`SIGSEGV` など（[シグナル](../signal/README.md)）。

終了すると、カーネルはメモリ・fd・ほとんどの資源を解放します。ただし **`task_struct` の一部（PID・終了コード・CPU 時間の集計）は残します**。親が「子はどう終わったか」を後で聞けるようにするためです。この「中身は空だが、結果だけ残っている」状態が **ゾンビ（Z）** です。

親は `wait()` / `waitpid()` を呼んで結果を受け取ります。これを **回収（reap）** といい、ここで初めて PID が解放されます（[wait(2)](https://man7.org/linux/man-pages/man2/wait.2.html)）。子が終わると、親には `SIGCHLD` が送られるので、親はそれを合図に回収できます。

```mermaid
sequenceDiagram
    participant p as 親
    participant k as カーネル
    participant c as 子
    c->>k: exit(3)
    Note over c: メモリ・fd を解放<br>PID と終了コードだけ残る（Z）
    k-->>p: SIGCHLD
    p->>k: waitpid()
    k-->>p: 終了コード 3
    Note over c: ここで PID が解放される
```

シェルの `$?` は、bash が子を回収して受け取った終了コードです。シグナルで終わった子は、bash では `128 + シグナル番号`（SIGKILL なら 137）と表されます。

## 3. ゾンビ: 親が回収しないと残り続ける

ゾンビ自体はメモリをほとんど使いません。困るのは **PID を占有し続ける** ことです。親が `wait` を呼ばないバグがあると、ゾンビが溜まり続け、やがて PID（あるいは cgroup の `pids.max`）を使い切って新しいプロセスを作れなくなります。

- ゾンビは kill できません。もう死んでいるからです。消すには、**親に回収させる** か、**親を終わらせる**（すると次節の仕組みで引き取られて回収される）しかありません。
- 親が `SIGCHLD` を明示的に `SIG_IGN` にすると、子は終了時に自動で回収され、ゾンビになりません（[sigaction(2)](https://man7.org/linux/man-pages/man2/sigaction.2.html)）。

```bash
# わざとゾンビを作る: 親（sh）が sleep の間、子（true）を回収しない
sh -c 'true & exec sleep 30' &
sleep 1; ps -o pid,ppid,stat,cmd --ppid $!   # STAT が Z の行が見える
```

## 4. 孤児: 親が先に死んだ子

子より先に親が終わると、その子は **孤児** になります。孤児は放っておかれず、カーネルが新しい親を割り当てます（reparent）。

- 既定では、その PID namespace の **PID 1** が新しい親になる。
- ただし、祖先の中に **subreaper**（`prctl(PR_SET_CHILD_SUBREAPER)` を設定したプロセス。Linux 3.4〜）がいれば、一番近い subreaper が親になる（[prctl(2)](https://man7.org/linux/man-pages/man2/prctl.2.html)）。systemd のユーザーインスタンスや、containerd-shim などが使っている。

新しい親は、孤児が終わったときに回収する責任を引き継ぎます。**「親を失ったプロセスはすべて最後に PID 1 に集まり、PID 1 が回収する」** のが、ゾンビが溜まらないための最後の砦です。

## 5. PID 1 の役目

PID 1（init）は特別なプロセスで、次の3つを引き受けます。

1. **孤児の引き取りと回収**: 4節のとおり。PID 1 は、自分が生んだ覚えのない子の `SIGCHLD` にも応えて `wait` する必要がある。
2. **シグナルの特別扱い**: PID 1 には、PID 1 自身がハンドラを設定したシグナルしか届かない。既定の動作で「終了する」はずの `SIGTERM` も、ハンドラが無ければ無視される。例外は祖先の PID namespace から送られた `SIGKILL` / `SIGSTOP` で、これは必ず届く（[pid_namespaces(7)](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html)）。
3. **終わると周りも終わる**: ホストの PID 1 が終わるとカーネルパニックになる。PID namespace の PID 1 が終わると、その namespace のほかのプロセスはすべて `SIGKILL` で終わらされる。

### コンテナでの問題

コンテナの中では、`ENTRYPOINT` に書いたプログラムが PID namespace の PID 1 になります。ところがアプリケーション（Node.js・Python・Java など）は、init の役目を引き受けるようには書かれていません。そのため次のことが起きます。

| 症状 | 原因 |
| --- | --- |
| `docker stop` / Pod の削除で、猶予期間いっぱい待たされてから強制終了される | アプリが `SIGTERM` のハンドラを設定していないので、PID 1 として無視される。猶予が切れて `SIGKILL` が来るまで終わらない |
| コンテナの中にゾンビが溜まる | アプリが子プロセス（シェル経由のコマンドなど）を起動し、その孫が孤児になって PID 1 に来ても、アプリは `wait` しない |
| シェル形式の `CMD npm start` でシグナルがアプリに届かない | PID 1 が `/bin/sh` になり、sh が子にシグナルを中継しない |

対策:

- 小さな init（[tini](https://github.com/krallin/tini)、`docker run --init`、dumb-init）を PID 1 に置き、アプリをその子にする。init がシグナルを中継し、孤児を回収する。
- アプリ自身で `SIGTERM` のハンドラを書く（グレースフルシャットダウン。[グレースフルシャットダウン](../../../backend/lifecycle/graceful-shutdown/README.md)）。
- `CMD ["node", "server.js"]` のように exec 形式で書き、間にシェルを挟まない。
- Kubernetes では Pod 内で PID namespace を共有する設定（`shareProcessNamespace: true`）にすると、pause コンテナが PID 1 になって回収を引き受ける。

## まとめ

- 状態は R / S / D / T / Z。D はシグナルで起きず、load average にも数えられる。
- 終了したプロセスは親が `wait` で回収するまでゾンビとして残り、PID を占有する。
- 親が先に死んだ孤児は、subreaper か PID 1 に引き取られる。
- PID 1 は孤児の回収・シグナルの特別扱い・道連れ終了という特別な役目を持つ。コンテナでは小さな init を置くのが定石。

次: [04 スレッド](./04-thread.md)
