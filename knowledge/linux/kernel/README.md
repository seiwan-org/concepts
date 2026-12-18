# linux/kernel

[Linux](../README.md)の単元「カーネルとプロセス」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [kernel-userspace](kernel-userspace/README.md) | カーネルとユーザー空間（特権モード・システムコール・libc・カーネルが握る資源・「OS が何をしているか」の全体像） | — |
| 2 | [process](process/README.md) | プロセスとスレッド（fork / exec・親子関係・プロセスの状態・ゾンビと孤児・PID 1 の役目・スレッドとの違い） | — |
| 3 | [signal](signal/README.md) | シグナル（送られ方と届き方・既定の動作とハンドラ・SIGTERM / SIGKILL / SIGCHLD・PID 1 とシグナル・終了コード） | — |
| 4 | [scheduler](scheduler/README.md) | スケジューラと CPU 時間（実行可能キュー・EEVDF / CFS・nice と重み・コンテキストスイッチ・load average・CPU 制限の実体） | — |
<!-- topics:end -->
