# 概念勉強

技術の概念を勉強した記録を置くリポジトリ。長く読み返す解説と、短期の勉強メモをフォルダで分けている。

| フォルダ | 中身 |
| --- | --- |
| [knowledge/](knowledge/README.md) | 長期の参考書。分野 > 単元 > トピックの3段にまとめた解説 |
| [scratch/](scratch/AGENTS.md) | 短期の勉強メモ。月ごとのフォルダに置き、古くなったら消す |

## 使い方

- 読む: [knowledge/README.md](knowledge/README.md) から、分野 → 単元 → トピックの順に辿る。一覧の並びが学ぶ順。階層と順番の正本は親リポジトリ engineer-learn の `learning/curriculum.yaml` で、`knowledge/curriculum.yaml` はその生成コピー（手で直さない）。
- 書く: 残す解説は `knowledge/`、書き留めは `scratch/` に置く。書き方は各フォルダの `AGENTS.md` を参照。
- エージェント向けのルールは [AGENTS.md](AGENTS.md) にまとめている。

## エージェント用スキル

スキルの実体は `.claude/skills/` にある。`.agents/skills` はそこへのシンボリックリンクで、Codex など Claude Code 以外のエージェントも同じスキルを使える（Windows で clone するとシンボリックリンクがただのテキストファイルになることがある）。

| スキル | 用途 | 前提条件 |
| --- | --- | --- |
| `scratch-note` | 気になったことを `scratch/` に短期メモとして書く | なし |
| `knowledge-topic` | 長期の解説トピックを `knowledge/` に作る・書き足す（scratch からの昇格も） | なし |
| `web-lookup` | Web 検索・公式ドキュメント・ライブラリ API・既知 URL の本文取得 | uv。検索先によっては API キー（使う人だけ用意する） |
| `diagram` | 図の形式（Mermaid・画像・HTML）の選び方と Mermaid の書き方。`just mermaid` で描画を検査する | 検査を使うときだけ uv・pnpm・Chrome |
| `imagegen-cli` | 解説用の画像・アイコンの生成 | `imagegen` CLI と `OPENAI_API_KEY` か `GEMINI_API_KEY`。使う人だけ用意する。無ければこのスキルが使えないだけで、ほかに影響はない |

- `imagegen-cli` は API の課金が発生する。依頼があるときだけ使う。
- 既製スキル（`web-lookup`・`imagegen-cli`）は seiwan が skill-tools で入れてコミットしている。更新も seiwan 側で行う（`.skill-tools/` はローカルの絶対パスを含むためコミットしない）。`scratch-note`・`knowledge-topic`・`diagram` はこのリポジトリ用に書いたスキルで、ここで直す。
- スキルの置き方の規約は [AGENTS.md](AGENTS.md)「共通ベースライン」8。
- 教材を読む・テストする・採点する学習（ブラウザの章画面・テスト画面と進捗の記録）は、親リポジトリ engineer-learn のルートを開いて行う（ルートの `interactive-learning` スキルと `learning/`）。このリポジトリには学習用のスキルを置かない。
