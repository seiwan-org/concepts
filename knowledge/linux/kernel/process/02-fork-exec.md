# fork と exec ― プロセスはどう生まれるか

対象: [01 プロセスとは](./01-what-is-process.md) を読んだ人
ゴール: シェルがコマンドを実行するまでの fork → exec → wait の流れを説明できる。fork で何が引き継がれ、exec で何が置き換わるか（何が残るか）を言える。Copy-on-Write で fork が速い理由を言える

---

## 1. 「新しいプロセスを作る」と「別のプログラムを動かす」は別の操作

Unix 系 OS では、プロセスの起動を2つの操作に分けています。

| 操作 | システムコール | すること |
| --- | --- | --- |
| 複製 | `fork()`（Linux の実体は `clone()`） | 自分とほぼ同じ子プロセスを作る。プログラムは同じまま |
| 置き換え | `execve()` | 今のプロセスの中身を、別のプログラムに入れ替える。PID は同じまま |

「新しいプログラムを新しいプロセスで動かす」には、fork してから、子が exec します。

## 2. シェルがコマンドを動かす流れ

ターミナルで `ls` を打ったとき、シェル（bash）の中では次のことが起きます。

```mermaid
sequenceDiagram
    participant sh as bash（親）
    participant k as カーネル
    participant ch as 子プロセス
    sh->>k: fork()
    k-->>sh: 子の PID を返す
    k-->>ch: 0 を返す（子として動き始める）
    ch->>ch: リダイレクトなどの準備（fd の付け替え）
    ch->>k: execve("/usr/bin/ls", ...)
    Note over ch: 中身が ls に置き換わる（PID は同じ）
    sh->>k: wait()（子の終了を待つ）
    ch->>k: exit(0)
    k-->>sh: 子の終了コード 0 を返す
```

C で書くと次の形です。`fork()` は **1回呼んで2回返る** のが特徴で、戻り値で親か子かを見分けます。

```c
pid_t pid = fork();
if (pid == 0) {
    // 子: ここで準備してから別のプログラムに置き換わる
    execlp("ls", "ls", "-l", (char *)NULL);
    _exit(127);            // exec が失敗したときだけここに来る
} else if (pid > 0) {
    // 親: 子の終了を待つ
    int status;
    waitpid(pid, &status, 0);
} else {
    perror("fork");        // プロセスを作れなかった
}
```

fork と exec が分かれていると、**その間に子の環境を整えられる** のが利点です。シェルの `ls > out.txt` は、子が exec の前に fd 1 を `out.txt` に付け替える（`dup2`）ことで実現しています。ls 自身はリダイレクトのことを何も知りません。

## 3. fork で何が引き継がれるか

子は親の `task_struct` の持ち物をほぼコピーして生まれます（[fork(2)](https://man7.org/linux/man-pages/man2/fork.2.html)）。

| 項目 | 子では |
| --- | --- |
| メモリ（アドレス空間） | 同じ内容のコピー（Copy-on-Write。4節） |
| fd 表 | コピー。**同じ「開いたファイル」を指す** ので、ファイルのオフセットは親と共有 |
| カレントディレクトリ・環境変数・UID / GID | 同じ |
| シグナルのハンドラ設定 | 同じ |
| namespace・cgroup | 同じ |
| PID | 新しい番号。PPID は親の PID |
| 未処理のシグナル・タイマー・ロック（`fcntl` のレコードロック） | 引き継がない |
| スレッド | **fork を呼んだスレッドだけ**。ほかのスレッドは子に存在しない（[04](./04-thread.md)） |

## 4. Copy-on-Write: fork が速い理由

メモリを丸ごとコピーすると、数 GB のプロセスの fork は重くなるはずです。実際は **Copy-on-Write（CoW）** で避けています。

1. fork 直後、親と子は **同じ物理メモリのページ** を指す。ページは両方から読み取り専用にしておく。
2. どちらかが書き込もうとすると、ページフォルトが起き、カーネルがそのページだけをコピーして書き込める状態にする。
3. 書き込まれなかったページは、最後まで共有されたまま。

fork の直後に exec するなら、ほとんどのページは書き込まれないまま捨てられるので、コピーはほぼ起きません。ページとページフォルトの仕組みは [仮想メモリ](../../memory/virtual-memory/README.md) で扱います。

> 余談: Redis の RDB 保存は、fork した子がメモリの「その瞬間のスナップショット」をディスクに書く、という CoW の性質をそのまま使っています。親が書き込みを続けるほどページのコピーが増え、メモリ使用量が膨らみます（[Redis の仕組み](../../../db/redis/internals/README.md)）。

## 5. exec で何が置き換わり、何が残るか

`execve()` は、今のプロセスのアドレス空間を捨てて、新しいプログラムを読み込み、その入口から実行し直します（[execve(2)](https://man7.org/linux/man-pages/man2/execve.2.html)）。成功すると **呼び出し元には戻りません**（戻ってくるのは失敗したときだけ）。

| 項目 | exec の後 |
| --- | --- |
| アドレス空間（コード・ヒープ・スタック） | 捨てて、新しいプログラムのものになる |
| PID・PPID | **そのまま** |
| fd 表 | **そのまま**。ただし close-on-exec（`O_CLOEXEC` / `FD_CLOEXEC`）の付いた fd は閉じる |
| ハンドラを設定したシグナル | 既定の動作に戻る（ハンドラのコードはもう無いので） |
| 無視（`SIG_IGN`）にしたシグナル | 無視のまま |
| UID / GID・カレントディレクトリ・namespace・cgroup | そのまま（setuid ビットのファイルなら実効 UID が変わる） |
| スレッド | 呼んだスレッド以外はすべて消える |

「fd がそのまま残る」ことが、標準入出力のリダイレクトやパイプを成り立たせています。一方で、親が開いていたファイルやソケットを子のプログラムに意図せず渡してしまう原因にもなります。今の言語ランタイムの多くが fd を既定で close-on-exec にしているのはこのためです。

## 6. fork + exec 以外の作り方

| 方法 | 特徴 |
| --- | --- |
| `vfork()` | 子が exec するまで親を止め、メモリを共有する。CoW の準備すら省く古い最適化 |
| `posix_spawn()` | fork + exec を1つの関数にまとめた標準 API。glibc は内部で `clone(CLONE_VM | CLONE_VFORK)` を使い、大きなプロセスからでも速く起動できる（[posix_spawn(3)](https://man7.org/linux/man-pages/man3/posix_spawn.3.html)） |
| `clone()` / `clone3()` | Linux 固有の本体。何を共有するかをフラグで細かく選べる。スレッドもコンテナの起動もこれ（[clone(2)](https://man7.org/linux/man-pages/man2/clone.2.html)） |

`clone()` に `CLONE_NEWPID` や `CLONE_NEWNS` などのフラグを付けると、子は新しい namespace の中で生まれます。コンテナランタイム（runc）がコンテナのプロセスを作るときの基本の形です（[namespace](../../isolation/namespace/README.md)）。

## 7. 確かめる

```bash
# bash が fork（clone）→ execve する様子を見る
strace -f -e trace=clone,clone3,execve,wait4 bash -c 'ls > /dev/null'

# exec しても PID が変わらないことを見る
bash -c 'echo "bash: $$"; exec sleep 30' &
ps -o pid,cmd -p $!      # 同じ PID が sleep になっている
```

## まとめ

- プロセスは fork（複製）で生まれ、exec（置き換え）で別のプログラムになる。その間に fd の付け替えなどの準備ができる。
- fork はメモリを Copy-on-Write で共有するので速い。
- exec で PID と fd は残る。close-on-exec の付いた fd だけ閉じる。

次: [03 終了と回収](./03-exit-and-reap.md)
