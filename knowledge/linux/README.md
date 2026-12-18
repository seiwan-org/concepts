# linux

Linux の根本の仕組み（カーネルとプロセス・メモリ・ファイル・権限と隔離・ネットワーク・起動）の分野。コマンドの使い方ではなく、コンテナや Kubernetes の土台になる仕組みを学ぶ。単元ごとのトピックの一覧（上から順に読む）。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
### [カーネルとプロセス](kernel/README.md)

| トピック | 内容 |
| --- | --- |
| [kernel/kernel-userspace](kernel/kernel-userspace/README.md) | カーネルとユーザー空間（特権モード・システムコール・libc・カーネルが握る資源・「OS が何をしているか」の全体像） |
| [kernel/process](kernel/process/README.md) | プロセスとスレッド（fork / exec・親子関係・プロセスの状態・ゾンビと孤児・PID 1 の役目・スレッドとの違い） |
| [kernel/signal](kernel/signal/README.md) | シグナル（送られ方と届き方・既定の動作とハンドラ・SIGTERM / SIGKILL / SIGCHLD・PID 1 とシグナル・終了コード） |
| [kernel/scheduler](kernel/scheduler/README.md) | スケジューラと CPU 時間（実行可能キュー・EEVDF / CFS・nice と重み・コンテキストスイッチ・load average・CPU 制限の実体） |

### [メモリ](memory/README.md)

| トピック | 内容 |
| --- | --- |
| [memory/virtual-memory](memory/virtual-memory/README.md) | 仮想メモリ（アドレス空間・ページとページテーブル・ページフォルト・mmap・共有ライブラリ・Copy-on-Write・RSS / VSZ の意味） |
| [memory/page-cache-oom](memory/page-cache-oom/README.md) | ページキャッシュとメモリ不足（ページキャッシュ・回収（reclaim）・swap・「空きメモリ」の読み方・OOM killer の選び方） |

### [ファイルとストレージ](filesystem/README.md)

| トピック | 内容 |
| --- | --- |
| [filesystem/file-descriptor](filesystem/file-descriptor/README.md) | ファイルディスクリプタと「すべてはファイル」（fd・標準入出力とリダイレクト・パイプ・ソケット・fd の継承・/proc と /sys） |
| [filesystem/vfs-mount](filesystem/vfs-mount/README.md) | VFS とマウント（inode と dentry・ハードリンクとシンボリックリンク・マウントの木・bind mount・tmpfs・overlayfs・chroot / pivot_root） |
| [filesystem/io-model](filesystem/io-model/README.md) | I/O の仕組み（ブロッキングとノンブロッキング・select / epoll・io_uring・ページキャッシュ経由の書き込みと fsync・ブロックデバイス） |

### [権限と隔離](isolation/README.md)

| トピック | 内容 |
| --- | --- |
| [isolation/users-permissions](isolation/users-permissions/README.md) | ユーザーと権限（UID / GID・パーミッション・setuid・root の特別扱い・capabilities による root 権限の分割） |
| [isolation/namespace](isolation/namespace/README.md) | namespace（種類ごとに何が分かれるか・clone / unshare / setns・PID / mount / network / user namespace・/proc から見える姿） |
| [isolation/cgroup](isolation/cgroup/README.md) | cgroup（cgroup v2 の木・コントローラ・CPU の重みと上限・メモリの上限と OOM・I/O と PID 数の制限・systemd との関係） |
| [isolation/seccomp-lsm](isolation/seccomp-lsm/README.md) | seccomp と LSM（システムコールの絞り込み・AppArmor / SELinux・no_new_privs・多層で操作を絞る考え方） |

### [ネットワーク](network/README.md)

| トピック | 内容 |
| --- | --- |
| [network/socket-stack](network/socket-stack/README.md) | ソケットとネットワークスタック（ソケットと fd・TCP の状態とバックログ・カーネル内のパケットの通り道・ポートと bind・ループバック） |
| [network/virtual-network](network/virtual-network/README.md) | 仮想ネットワークと netfilter（network namespace・veth・bridge・ルーティング・netfilter / iptables / nftables・NAT・コンテナ間通信の実体） |

### [起動とサービス管理](boot/README.md)

| トピック | 内容 |
| --- | --- |
| [boot/boot-systemd](boot/boot-systemd/README.md) | 起動の流れと systemd（ブートローダ・カーネル・initramfs・PID 1・unit と依存関係・サービスの停止とシグナル・cgroup によるサービス管理・journald） |
<!-- topics:end -->
