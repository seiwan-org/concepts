# プロセスとは ― カーネルが「実行中のプログラム」をどう表すか

対象: Linux でサーバーやコンテナを動かしているが、カーネルの中身はまだ知らない人
ゴール: 「プログラム」と「プロセス」の違いを説明できる。プロセスが持つもの（PID・アドレス空間・fd 表・資格情報など）を挙げ、`/proc` でそれを確かめられる

---

## 1. プログラムとプロセスは別物

- **プログラム**: ディスク上のファイル（`/usr/bin/python3` などの実行ファイル）。ただのバイト列で、何もしない。
- **プロセス**: そのプログラムを **実行している最中の状態**。カーネルが「この実行には、このメモリ・このファイル・この権限を割り当てている」と記録しているもの。

同じ `/usr/bin/python3` から 10 個のプロセスを起動できます。プログラムは1つでも、メモリの中身・開いているファイル・現在の実行位置はそれぞれ別です。

## 2. カーネルの中のプロセス: task_struct

Linux カーネルは、プロセス（正確には後で説明する「タスク」）を1つにつき1個の構造体 `task_struct` で表します（[include/linux/sched.h](https://github.com/torvalds/linux/blob/master/include/linux/sched.h)）。`task_struct` はほかの構造体を指していて、それぞれがプロセスの持ち物を表します。

```mermaid
flowchart LR
    task["task_struct<br>（1プロセス = 1つ）"]
    pid["PID・親へのポインタ<br>・子のリスト"]
    mm["mm_struct<br>アドレス空間（メモリ）"]
    files["files_struct<br>fd 表（開いているファイル）"]
    fs["fs_struct<br>カレントディレクトリ・root"]
    cred["cred<br>UID / GID・capabilities"]
    sig["signal_struct / sighand<br>シグナルの設定"]
    ns["nsproxy<br>所属する namespace"]
    task --> pid
    task --> mm
    task --> files
    task --> fs
    task --> cred
    task --> sig
    task --> ns
```

| 持ち物 | 中身 | 詳しく学ぶトピック |
| --- | --- | --- |
| PID・親子関係 | プロセス番号、親プロセス、子プロセスの一覧 | この章と [03 終了と回収](./03-exit-and-reap.md) |
| アドレス空間 | コード・データ・ヒープ・スタック・共有ライブラリの配置 | [仮想メモリ](../../memory/virtual-memory/README.md) |
| fd 表 | 開いているファイル・パイプ・ソケットの番号表 | [ファイルディスクリプタ](../../filesystem/file-descriptor/README.md) |
| カレントディレクトリ・root | 相対パスの起点、`/` がどこか | [VFS とマウント](../../filesystem/vfs-mount/README.md) |
| 資格情報 | UID / GID、capabilities | [ユーザーと権限](../../isolation/users-permissions/README.md) |
| シグナルの設定 | 各シグナルのハンドラ、ブロック中のシグナル | [シグナル](../signal/README.md) |
| namespace | どの PID / mount / network namespace に属するか | [namespace](../../isolation/namespace/README.md) |
| CPU の状態 | レジスタ（実行位置など）。止まっている間はここに保存される | [スケジューラ](../scheduler/README.md) |
| cgroup | どの cgroup に属し、どれだけ資源を使えるか | [cgroup](../../isolation/cgroup/README.md) |

ここで大事なのは、**持ち物ごとに別の構造体になっている** ことです。複数の `task_struct` が同じ `mm_struct` や `files_struct` を指せば、メモリやファイルを共有できます。これがスレッドの正体で、[04 スレッド](./04-thread.md) で扱います。

## 3. PID

PID（Process ID）はプロセスを指す番号です。

- 新しいプロセスには、使われていない番号が順に割り当てられます。上限は `/proc/sys/kernel/pid_max` で、超えると小さい番号に戻って空きを探します。上限の値は環境によって違うので、`cat /proc/sys/kernel/pid_max` で確かめます。
- プロセスが終わって **回収される** と、番号は再利用されます（[03](./03-exit-and-reap.md)）。「PID を覚えておいて後で kill する」と、別のプロセスを殺す危険があるのはこのためです。これを避ける仕組みとして pidfd（Linux 5.3〜、[pidfd_open(2)](https://man7.org/linux/man-pages/man2/pidfd_open.2.html)）があります。
- PID namespace の中では、同じプロセスが別の番号に見えます。コンテナの中で PID 1 のプロセスが、ホストからは PID 23456 に見える、という形です（[namespace](../../isolation/namespace/README.md)）。

## 4. /proc で中身を見る

`/proc/{PID}/` には、カーネルがそのプロセスについて持っている情報がファイルとして見えます（[proc(5)](https://man7.org/linux/man-pages/man5/proc.5.html)）。自分自身は `/proc/self/` で見られます。

```bash
cat /proc/self/status | head -12   # 名前・状態・PID・親 PID・UID など
ls -l /proc/self/fd                # fd 表（0,1,2 = 標準入力・出力・エラー）
cat /proc/self/maps | head         # アドレス空間の配置
readlink /proc/self/exe            # 実行しているプログラムのパス
readlink /proc/self/cwd            # カレントディレクトリ
cat /proc/self/cgroup              # 所属する cgroup
ls -l /proc/self/ns                # 所属する namespace
```

`status` の主な行:

| 行 | 意味 |
| --- | --- |
| `State` | 状態（R / S / D / Z など。[03](./03-exit-and-reap.md)） |
| `Tgid` | スレッドグループ ID。ユーザーから見た「PID」 |
| `Pid` | このタスク自身の ID（スレッドなら TID）。[04](./04-thread.md) |
| `PPid` | 親プロセスの PID |
| `Uid` / `Gid` | 実 / 実効 / 保存 / ファイルシステム用の 4 つの ID |
| `Threads` | スレッドの数 |
| `VmRSS` | 実際に物理メモリに載っている量 |

`ps` や `top` も、この `/proc` を読んで表示しているだけです。

## 5. プロセスは木になっている

すべてのプロセスには親がいます（PID 1 を除く）。起動直後のカーネルが PID 1（多くのディストリビューションでは systemd）を作り、ほかのプロセスはすべてその子孫です。

```bash
pstree -p | head -20    # 木の形で表示
ps -eo pid,ppid,stat,cmd --forest | head -20
```

どうやって子が生まれるのか（fork と exec）が次の章です。

## まとめ

- プロセスは「プログラムを実行中の状態」で、カーネルは `task_struct` 1つで表す。
- `task_struct` は持ち物ごとに別の構造体を指す。共有の仕方を変えるとスレッドになる。
- PID は再利用される。中身は `/proc/{PID}/` で見られる。

次: [02 fork と exec](./02-fork-exec.md)
