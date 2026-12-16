# HTTP サーバーの止め方 ― 受付を止めて、処理中を終わらせる

対象: Web API や Web アプリのサーバーを書く人
ゴール: HTTP サーバーをグレースフルに止める手順を説明でき、keep-alive や WebSocket のような「終わらない接続」の扱いを決められるようになる

---

## 1. HTTP サーバーの4段階

01 章の4段階を HTTP サーバーに当てはめると次のようになります。

```mermaid
flowchart TB
    a["SIGTERM を受け取る"] --> b["(必要なら) 少し待つ<br>LB が振り分け先から外すまで"]
    b --> c["リスナーを閉じる<br>新しい接続を受けない"]
    c --> d["アイドルな keep-alive 接続を閉じる"]
    d --> e["処理中のリクエストが<br>終わるのを待つ（期限つき）"]
    e --> f["残った接続を強制的に閉じる"]
    f --> g["後片付け → exit 0"]
```

「少し待つ」の段は、LB や Kubernetes が振り分け先から外すまでの時間を稼ぐためのものです。基盤によって要否が変わるので [06 章](./06-kubernetes.md)・[07 章](./07-cloud.md) で扱います。この章ではそれ以降を見ます。

## 2. リスナーを閉じる

リスナー（listen しているソケット）を閉じると、OS は新しい TCP 接続を拒否するようになります。クライアントから見ると「接続拒否（connection refused）」です。

- LB の配下なら、LB はその接続失敗を受けて別のインスタンスに再試行することがありますが、**再試行するかどうかは LB の種類と設定次第** です。だからこそ、リスナーを閉じる前に LB から外れていることが理想です。
- リスナーを閉じても、**すでに確立した接続はそのまま** 残ります。ここからが本題です。

## 3. keep-alive 接続の扱い

HTTP/1.1 では、1本の TCP 接続で複数のリクエストを順に送る **keep-alive** が標準です。LB とアプリの間も、たいてい keep-alive で接続を使い回しています。

接続の状態は2つに分けられます。

| 状態 | 意味 | 停止時の扱い |
| --- | --- | --- |
| アクティブ | リクエストを処理中 | 応答を返し終わるまで待つ |
| アイドル | 応答を返し終え、次のリクエストを待っている | すぐ閉じてよい |

ただし、アイドルな接続を閉じる瞬間に、クライアントが次のリクエストを送ってくることがあります（閉じるのと送るのが行き違う）。これを減らすために、停止中の応答には **`Connection: close` ヘッダー** を付けて「この応答のあと接続を閉じる」とクライアントに伝えるのが定石です。多くのサーバー実装は停止中に自動でこれを行います。

HTTP/2 では1本の接続に複数のストリームが流れるため、`Connection: close` の代わりに **GOAWAY フレーム** を送ります。GOAWAY は「このストリーム ID より後の新しいストリームは処理しない」という宣言で、クライアントは新しいリクエストを別の接続で送り直します。

出典: [RFC 9112 §9.6 Tear-down](https://www.rfc-editor.org/rfc/rfc9112#section-9.6)、[RFC 9113 §6.8 GOAWAY](https://www.rfc-editor.org/rfc/rfc9113#section-6.8)

### LB のアイドルタイムアウトとの関係

アプリ側の keep-alive のアイドルタイムアウトが LB 側より **短い** と、LB が使い回そうとした接続をアプリが先に閉じてしまい、停止とは関係なく 502 が散発します。一般に **アプリのアイドルタイムアウト > LB のアイドルタイムアウト** にしておきます（例: AWS ALB の既定は 60 秒）。

出典: [Application Load Balancer — Connection idle timeout](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-load-balancer-attributes.html#connection-idle-timeout)

## 4. 処理中のリクエストを待つ

アクティブなリクエストが終わるのを待ちます。ここで必ず **期限** を設けます。

- 期限が無いと、遅い外部 API を呼んでいるリクエストが1つあるだけで停止が止まり、基盤の SIGKILL が先に来ます。
- 期限は「通常のリクエストのタイムアウト（の上限）」より少し長く、「基盤の猶予」より短くします（[08 章](./08-timeout-budget.md)）。
- 期限が来たら、残った接続を強制的に閉じて後片付けに進みます。

処理中のリクエストにも「止まり始めた」ことを伝えられると、より丁寧です。例えば Go ならリクエストのコンテキストをキャンセルできるようにしておくと、長い処理が途中で区切りをつけられます。

## 5. 終わらない接続: WebSocket・SSE・ロングポーリング

WebSocket や Server-Sent Events（SSE）は、1本の接続が何分も何時間も続きます。「処理が終わるのを待つ」と、永遠に待つことになります。

この種の接続は、待つのではなく **アプリから閉じて、クライアントに再接続させる** のが基本です。

1. 停止が始まったら、サーバーから「閉じるよ」と伝える（WebSocket なら Close フレーム。ステータスコード 1001 Going Away が意味として合う）。
2. クライアントは自動で再接続する作りにしておく（指数バックオフ + ジッターで、一斉に再接続が集中しないようにする）。
3. 再接続は LB によって別のインスタンスに振り分けられる。

クライアントが再接続できる前提で設計すること自体が、グレースフルシャットダウンの一部です。

出典: [RFC 6455 §7.4.1 Defined Status Codes](https://www.rfc-editor.org/rfc/rfc6455#section-7.4.1)

## 6. 主要なランタイム・フレームワークの例

多くのランタイムは上の流れを実装した API を持っています。細かい挙動は版によって変わるため、使う版のドキュメントで確かめます。

| ランタイム / フレームワーク | API・設定 | 補足 |
| --- | --- | --- |
| Go `net/http` | `server.Shutdown(ctx)` | リスナーを閉じ、アイドル接続を閉じ、アクティブな接続がアイドルになるまで待つ。ctx の期限で打ち切る。WebSocket などハイジャックされた接続は対象外で、`RegisterOnShutdown` で自分で閉じる |
| Node.js `http` | `server.close()` | 新しい接続を止め、既存の接続が閉じるのを待つ。`closeIdleConnections()`・`closeAllConnections()` で接続を閉じられる |
| Spring Boot | `server.shutdown=graceful` | 待つ期限は `spring.lifecycle.timeout-per-shutdown-phase`（既定 30 秒） |
| ASP.NET Core | `HostOptions.ShutdownTimeout` | 既定 30 秒 |
| Python（uvicorn） | `--timeout-graceful-shutdown` | 未指定だと処理中が終わるまで待ち続ける |
| Python（gunicorn） | `--graceful-timeout` | 既定 30 秒。過ぎるとワーカーを強制終了 |

出典: [Go net/http Server.Shutdown](https://pkg.go.dev/net/http#Server.Shutdown)、[Node.js http server.close](https://nodejs.org/api/http.html#serverclosecallback)、[Spring Boot — Graceful Shutdown](https://docs.spring.io/spring-boot/reference/web/graceful-shutdown.html)、[ASP.NET Core — Generic Host shutdown timeout](https://learn.microsoft.com/aspnet/core/fundamentals/host/generic-host#shutdowntimeout)、[uvicorn settings](https://www.uvicorn.org/settings/)、[gunicorn settings](https://docs.gunicorn.org/en/stable/settings.html#graceful-timeout)

### Go の例: よくある書き間違い

```go
srv := &http.Server{Addr: ":8080", Handler: mux}

go func() {
    if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
        log.Fatal(err)
    }
}()

ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
defer stop()
<-ctx.Done()

shutdownCtx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
defer cancel()
if err := srv.Shutdown(shutdownCtx); err != nil {
    log.Printf("graceful shutdown timed out: %v", err)
    srv.Close() // 残った接続を強制的に閉じる
}
// ここで DB などの後片付け（05 章）
```

`Shutdown` を呼ぶと `ListenAndServe` はすぐに `ErrServerClosed` を返します。**`ListenAndServe` が返った時点で main を抜けてしまう** と、処理中のリクエストを待たずにプロセスが終わります。main は `Shutdown` が返るまで待つ側に置きます。

### Node.js の例

```js
const server = app.listen(8080);

function shutdown() {
  server.close(async () => {   // すべての接続が閉じたら呼ばれる
    await db.end();            // 後片付け（05 章）
    process.exit(0);
  });
  server.closeIdleConnections();
  // 期限: 20 秒で残りを強制的に閉じる
  setTimeout(() => {
    server.closeAllConnections();
  }, 20_000).unref();
}
process.once("SIGTERM", shutdown);
process.once("SIGINT", shutdown);
```

## 7. ヘルスチェックをどうするか

停止が始まったら、**readiness（受付可能か）のヘルスチェックを失敗させる** 作りがよく紹介されます。LB がヘルスチェックの失敗を見て振り分け先から外してくれることを期待したものです。

- ヘルスチェックで振り分けを決める LB（外部の LB、サービスメッシュの一部など）には効果があります。ただし外れるまでに「チェック間隔 × 失敗回数」の時間がかかります。
- Kubernetes の Service は、Pod が削除された時点でヘルスチェックの結果と関係なく振り分け先から外す処理を始めるので、この仕組みは必須ではありません（[06 章](./06-kubernetes.md)）。
- **liveness（生きているか）は失敗させない**。liveness が失敗すると、基盤が「壊れた」と判断して停止中のプロセスを再起動・強制終了しようとします。
