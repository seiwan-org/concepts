---
author: seiwan
date: 2026-12-12
status: open
---

# LSM（Linux Security Modules）は何をしているのか

[knowledge の 01-linux-primitives.md](../../knowledge/infra/container/linux-container-k8s/01-linux-primitives.md) では、LSM を「ファイルやネットワークへのアクセスをポリシーで制限する」の1行で済ませた。ここではその中身を掘る。知りたいのは次の3つ。

- LSM とは何で、AppArmor・SELinux とどういう関係か
- パーミッション・capabilities・seccomp と何が違うのか
- コンテナでは誰が・いつ設定しているのか

このメモは手元の知識から書いた。コマンドは Linux の実機でまだ確認していない。確認は「確かめたいこと」に残す。

## 一言でいうと

**LSM は、カーネルの中に用意された「ここで許可を尋ねる」ための差し込み口の集まり。** AppArmor や SELinux は、その差し込み口につながって「許可する・拒否する」を答えるモジュール。

- LSM = 枠組み（差し込み口。フックと呼ぶ）
- AppArmor・SELinux など = その枠組みに載る実装（セキュリティモジュール）

「LSM を設定する」と言うときは、実際には AppArmor か SELinux のポリシーを設定している。

## なぜ必要か: root でも縛りたい

Linux のふつうのアクセス制御は、ファイルの所有者とパーミッション（`rwx`）で決まる。これを DAC（任意アクセス制御）と呼ぶ。弱点が2つある。

- **root は素通り**する。root で動くプロセスが乗っ取られると、何でも読み書きされる。
- **ファイルの持ち主が自分で権限をゆるめられる**（`chmod 777`）。

LSM のモジュールは、管理者が決めたポリシーをカーネルが強制する。プロセスが root でも、ファイルの持ち主でも、ポリシーに無い操作は拒否される。これを MAC（強制アクセス制御）と呼ぶ。

## 仕組み: フック

カーネルの中の「操作を実行する直前」の場所に、LSM のフックが埋めてある。ファイルを開く・プログラムを実行する・ソケットで接続する・マウントする、など数百か所ある。

```mermaid
flowchart TD
    app["プロセスがシステムコールを呼ぶ<br>例: open で /etc/shadow を開く"]
    seccomp{"seccomp<br>このシステムコールは呼んでよいか"}
    dac{"DAC と capabilities<br>パーミッション上、許されるか"}
    lsm{"LSM のフック<br>ポリシー上、許されるか"}
    ok["操作を実行する"]
    ng["エラーを返す"]

    app --> seccomp
    seccomp -->|よい| dac
    seccomp -->|だめ| ng
    dac -->|許される| lsm
    dac -->|許されない| ng
    lsm -->|許される| ok
    lsm -->|許されない| ng
```

ポイント:

- **LSM は DAC のあとに尋ねられる。** パーミッションで拒否された操作は、LSM まで届かない。
- **LSM は「追加で拒否する」ことしかできない。** パーミッションで拒否された操作を、LSM が許可に変えることはない。
- 全部の関門を通ったときだけ、操作が実行される。

## ほかの「できる操作を絞る」機能との違い

| 機能 | 何を見て判断するか | 答えられる問いの例 |
| --- | --- | --- |
| パーミッション（DAC） | ファイルの所有者と `rwx` | このユーザーはこのファイルを読めるか |
| capabilities | プロセスが持つ特権の種類 | このプロセスはネットワーク設定を変えてよいか |
| seccomp | システムコールの番号と引数の値 | このプロセスは `mount` を呼んでよいか |
| LSM | 操作の対象（どのファイル・どのソケットか）とポリシー | このプロセスは `/etc/shadow` を読んでよいか |

seccomp と LSM は混同しやすい。違いは**対象が見えるかどうか**。

- seccomp はシステムコールの入口で判断する。引数がポインタのとき、その先の中身（ファイルのパスなど）は読めない。だから「`open` を禁止」はできるが、「`/etc/shadow` の `open` だけ禁止」はできない。
- LSM はカーネルがパスを解決したあとで判断する。どのファイルかが分かっているので、対象ごとに決められる。

## 主なモジュール

| モジュール | 対象の区別のしかた | 主に使われている場所 |
| --- | --- | --- |
| SELinux | ラベル（ファイルとプロセスに付ける名札） | RHEL・Fedora、Android |
| AppArmor | パス（ファイルの場所） | Ubuntu・Debian・SUSE |
| Landlock | プロセスが自分で自分に掛ける制限。root 権限が要らない | アプリが自分をサンドボックスにする用途 |
| Yama | `ptrace`（他プロセスの覗き見）の制限 | 多くのディストリビューションで有効 |
| BPF LSM | フックに eBPF プログラムをつなぐ | セキュリティ監視のツール |

### AppArmor: パスで書く

プログラムごとに「プロファイル」を書き、触ってよいパスを並べる。

```text
profile my-app {
  /etc/my-app/** r,        # 設定ファイルは読むだけ
  /var/log/my-app/* w,     # ログは書ける
  deny /etc/shadow r,      # これは読ませない
  network inet tcp,        # TCP は使える
}
```

読めば意味が分かるので始めやすい。モードは `enforce`（拒否する）と `complain`（拒否せず記録だけ）の2つ。

### SELinux: ラベルで書く

すべてのプロセスとファイルに `user:role:type:level` の形のラベルが付く。判断で主に使うのは `type`。「`httpd_t` のプロセスは、`httpd_sys_content_t` のファイルを読んでよい」のように、**type どうしの組み合わせ**でルールを書く。

- ファイルを移動してもラベルは付いたままなので、パスが変わっても扱いが変わらない。
- そのかわり、ラベルの付け間違いで動かなくなることが多い（`cp` したファイルが置き場所に合わないラベルを持つ、など）。
- モードは `enforcing`（拒否する）・`permissive`（記録だけ）・`disabled`。

### 同時に使えるか

モジュールは複数を重ねて有効にできる。その場合、**全員が許可したときだけ**操作が通る。ただし SELinux と AppArmor のような大きいモジュールは、ふつうどちらか1つだけを有効にする。有効なモジュールは次で分かる。

```sh
cat /sys/kernel/security/lsm
# 例: lockdown,capability,landlock,yama,apparmor
```

`capability` が並んでいるとおり、capabilities の判定も、内部では LSM のフックの1つとして実装されている。

## コンテナでの使われ方

コンテナは、ホストとカーネルを共有する。namespace で見える範囲を絞っても、カーネルの穴を突かれるとホストへ抜けられる。LSM は、抜けたあとにできることを減らす最後の関門になる。

設定は、ほかの機能と同じ経路で降りてくる。

| 層 | AppArmor | SELinux |
| --- | --- | --- |
| Kubernetes | `securityContext.appArmorProfile` | `securityContext.seLinuxOptions` |
| OCI の `config.json` | `process.apparmorProfile` | `process.selinuxLabel`、`linux.mountLabel` |
| 実際に適用する人 | runc（[runc のメモ](runc.md)の `runc init`） | 同じ |

適用のタイミング: `runc init` がアプリを `execve` する直前に、`/proc/self/attr/` の下のファイルへ「次の exec からこのプロファイル（ラベル）にする」と書き込む。だから runc 自身は縛られず、アプリだけが縛られる。

何も指定しないときの既定:

- **AppArmor のホスト**: Docker は `docker-default` というプロファイルを自動で付ける。`/proc` や `/sys` の危険な場所への書き込み、`mount` などを拒否する。
- **SELinux のホスト**: コンテナのプロセスは `container_t` という type で動く。さらにコンテナごとに違うカテゴリ（`s0:c123,c456` のような番号の組）が付く。type が同じでもカテゴリが違うと触れないので、**コンテナどうしが互いのファイルを触れない**。
  - ボリュームをマウントしたのに中で `Permission denied` になるのは、ホスト側のファイルのラベルがコンテナ用でないため。`docker run -v /data:/data:Z` の `:Z` は、そのラベルを付け直す指定。
- `--privileged` を付けると、これらの制限は外れる。

## 「root なのに Permission denied」のとき

パーミッションに問題が無いのに拒否されたら、LSM を疑う。拒否は記録に残る。

```sh
# AppArmor
sudo aa-status                       # 読み込まれているプロファイルと対象プロセス
sudo dmesg | grep 'apparmor="DENIED"'

# SELinux
getenforce                           # 現在のモード
ps -eZ                               # プロセスのラベル
ls -Z /path                          # ファイルのラベル
sudo ausearch -m avc -ts recent      # 拒否の記録（avc: denied）
```

切り分けのために一時的に記録だけのモード（AppArmor の `complain`、SELinux の `permissive`）にして、通るかどうかを見る方法がある。無効にしたままにはしない。

## 確かめたいこと

- Ubuntu の VM で `cat /sys/kernel/security/lsm` と `aa-status` を見る。
- `docker run` したコンテナの `/proc/{pid}/attr/current` を見て、`docker-default` が付いていることを確かめる。
- `--security-opt apparmor=unconfined` を付けたときと付けないときで、コンテナ内の `mount` の結果がどう変わるか。
- Fedora 系の VM で、`:Z` なしのボリュームが拒否されるのと、そのときの `avc: denied` の記録を見る。
- Kubernetes の `appArmorProfile` フィールドが、どのバージョンからアノテーションに代わって使えるようになったか（公式ドキュメントで確認する）。

## 出典

- LSM の概要（カーネルのドキュメント）: <https://docs.kernel.org/security/lsm.html>
- LSM の使い方（有効なモジュールの確認など）: <https://docs.kernel.org/admin-guide/LSM/index.html>
- Landlock: <https://docs.kernel.org/userspace-api/landlock.html>
- Docker の AppArmor（`docker-default`）: <https://docs.docker.com/engine/security/apparmor/>
- Kubernetes の AppArmor: <https://kubernetes.io/docs/tutorials/security/apparmor/>
- Kubernetes の Security Context（`seLinuxOptions`）: <https://kubernetes.io/docs/tasks/configure-pod-container/security-context/>
- OCI runtime-spec の `config.json`（`apparmorProfile`・`selinuxLabel`）: <https://github.com/opencontainers/runtime-spec/blob/main/config.md>
