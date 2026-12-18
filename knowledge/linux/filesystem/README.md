# linux/filesystem

[Linux](../README.md)の単元「ファイルとストレージ」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [file-descriptor](file-descriptor/README.md) | ファイルディスクリプタと「すべてはファイル」（fd・標準入出力とリダイレクト・パイプ・ソケット・fd の継承・/proc と /sys） | `concepts/linux/kernel/process` |
| 2 | [vfs-mount](vfs-mount/README.md) | VFS とマウント（inode と dentry・ハードリンクとシンボリックリンク・マウントの木・bind mount・tmpfs・overlayfs・chroot / pivot_root） | — |
| 3 | [io-model](io-model/README.md) | I/O の仕組み（ブロッキングとノンブロッキング・select / epoll・io_uring・ページキャッシュ経由の書き込みと fsync・ブロックデバイス） | `concepts/linux/memory/page-cache-oom` |
<!-- topics:end -->
