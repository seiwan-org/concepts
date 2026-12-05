# Vitest の時間テストを CI で再現する

時間を扱うテストの 5 つの落とし穴を Node.js 22 と Vitest 3.2.6 で再現する。固定 sleep の例では、ジョブを意図的に速くした場合と遅くした場合を同じ CI ランナーで試す。タイマーの復元漏れは同一ファイル内の後続テストで再現する。

```sh
npm ci
npm test
```

[`timing.test.js`](timing.test.js) が変更前と変更後のテストを実行する。Vitest のログでは Before の一部が赤くなる。[`check-reproductions.mjs`](check-reproductions.mjs) が、4 件の失敗が想定した理由で起きたことと、After がすべて成功したことを確認する。ワーカーを無効にしても通るケースは偽陽性として集計する。結果は GitHub Actions の実行概要にも表示する。
