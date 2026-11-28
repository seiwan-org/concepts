---
name: diagram
# writing-mermaid-diagrams v1.1.0 を元に改造（元の更新を取り込むときの目印）。skill-tools の管理からは外してある
# 同梱: renderer-differences.md（GitHub と VS Code の表示差）/ readability-techniques.md（見やすさ・保守しやすさ）
# 置き場所の規約の正本は knowledge/AGENTS.md・scratch/AGENTS.md。このファイルには図の選び方と描き方だけを書く
description: Draws diagrams for this repository's notes — choosing between a Mermaid diagram in the Markdown body, a concept image under assets/ (via imagegen-cli), or an interactive index.html, and writing Mermaid that renders correctly on GitHub and in VS Code preview and stays readable (no crossing edges, labeled arrows, stable node IDs). Use when a knowledge topic or scratch memo needs a diagram, figure, flowchart, sequence/state/ER diagram, illustration or interactive explainer, or when fixing a Mermaid diagram that breaks or is hard to read.
---

# diagram

このリポジトリのノートに図を入れる。まず「どの形式で描くか」を決め、Mermaid なら GitHub と VS Code のプレビューで崩れず読める形に書く。

## 1. 形式を選ぶ

| 形式 | 向いているもの | 置き場所 |
| --- | --- | --- |
| Mermaid | 構造・処理の流れ・状態遷移・シーケンス・ER など、テキストで直し続けたい図 | 本文の ` ```mermaid ` フェンスに直接書く |
| 画像 | 概念のイメージ・比喩など、構造ではなく印象を伝えたいもの | `knowledge/{分野}/{トピック}/assets/` |
| HTML | 値を変えて挙動を確かめたいもの（操作して理解する図解） | トピック直下の `index.html` |

- 迷ったら Mermaid。差分が読め、表示先を選ばない。
- **scratch では Mermaid だけを使う。** 画像・HTML は消す前提のメモには作らない。必要になったら knowledge へ昇格してから作る。
- **画像は依頼があるとき、または提案してユーザーが了承したときだけ作る**（生成は課金を伴う）。作るときは `imagegen-cli` スキルに従う。サイズ・スタイル・費用の判断はそちらが正本。
- HTML の手本は [knowledge/db/paging/index.html](../../../knowledge/db/paging/index.html)。外部ファイルに依存しない1ファイルにし、トピックの `README.md` に紹介を1行書く（[knowledge/AGENTS.md](../../../knowledge/AGENTS.md)「`README.md` の本文」）。
- 画像は本文から相対パス（`assets/xxx.png`）で参照する。どこからも参照されない画像は `just lint` が警告する。

## 2. Mermaid を書く

1. [readability-techniques.md](readability-techniques.md) の技法（向きの選び方・エッジの間引き・subgraph・ノード ID とラベルの分離・矢印のラベル・コメント）を当てはめる。
2. 表示先は GitHub と VS Code のプレビューの2つ。枯れた構文（`flowchart`・`sequenceDiagram`・`classDiagram`・`stateDiagram-v2`・`erDiagram` の基本機能）に留め、`click`・ラベル内 HTML・`%%{init}%%` のテーマ上書きに頼らない。ただしラベル内の改行 `<br>` は両方で表示されるので使ってよい。理由と崩れたときの切り分けは [renderer-differences.md](renderer-differences.md)。
3. 構文に自信がない・新しい記法を使いたいときは、記憶だけで書かず `web-lookup` スキルで調べる（ライブラリの構文は `ctx`、既知の URL `https://mermaid.js.org/intro/syntax-reference.html` の本文は `tav`）。
4. レンダリングして目で確かめる。文法エラーが無いことと、交差が無く文字が読めることは別。人は VS Code のプレビューで見る。エージェントは図をスクラッチ用の場所に `.mmd` として抜き出し、mermaid-cli で PNG にして Read で見る（Chrome は手元のものを使う）。

   ```bash
   PUPPETEER_EXECUTABLE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
     pnpm dlx @mermaid-js/mermaid-cli@11.4.2 -i diagram.mmd -o diagram.png -s 1.5
   ```

5. ノードが20を超える・1枚で言いたいことが2つ以上あるなら分割する（readability-techniques.md「線が交差する」）。

## 対象外

- 数値データの本格的なグラフ。Mermaid の `pie`・`xychart-beta` 程度の単純なものは範囲内。
