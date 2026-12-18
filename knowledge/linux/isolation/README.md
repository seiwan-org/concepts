# linux/isolation

[Linux](../README.md)の単元「権限と隔離」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [users-permissions](users-permissions/README.md) | ユーザーと権限（UID / GID・パーミッション・setuid・root の特別扱い・capabilities による root 権限の分割） | `concepts/linux/filesystem/vfs-mount` |
| 2 | [namespace](namespace/README.md) | namespace（種類ごとに何が分かれるか・clone / unshare / setns・PID / mount / network / user namespace・/proc から見える姿） | `concepts/linux/kernel/process`・`concepts/linux/filesystem/vfs-mount` |
| 3 | [cgroup](cgroup/README.md) | cgroup（cgroup v2 の木・コントローラ・CPU の重みと上限・メモリの上限と OOM・I/O と PID 数の制限・systemd との関係） | `concepts/linux/kernel/scheduler`・`concepts/linux/memory/page-cache-oom` |
| 4 | [seccomp-lsm](seccomp-lsm/README.md) | seccomp と LSM（システムコールの絞り込み・AppArmor / SELinux・no_new_privs・多層で操作を絞る考え方） | — |
<!-- topics:end -->
