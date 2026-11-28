---
name: interactive-learning
description: Creates browser-based quizzes and readings with clickable terms and retrieves saved lessons and results. Use when a learner asks for an interactive lesson, wants to resume or retry one, reports an answer or a finished reading, asks to see a quiz they took before or review past mistakes, or asks to open the learning library.
meta:
  tag: []
  requires_repo_tools: none
  requires_env: none
  dependencies: none
  requires_install: none
  requires_hooks: none
  requires_skills: none
  status: experimental
  description: 会話とブラウザを行き来しながら、クイズと読み物で学習する
  version: 1.1.0
---

# ブラウザで進める対話学習

Python 3.11 以上を使い、学習者のブラウザからランタイムのループバック URL にアクセスできる環境で実行する。コマンド例の `python3` は、利用中の環境で同じ Python を起動する `python` や `py -3` に置き換えられる。`${CLAUDE_SKILL_DIR}` はこの `SKILL.md` があるディレクトリを指す。置換されない環境では配置先の絶対パスを使う。

## 教材を作って開く

1. 会話からテーマ・レベル・形式を決める。教材作成に必要な情報が足りないときだけ聞く。
2. [教材形式の入力仕様](references/material-format.txt) の列挙値、必須フィールド、ID の参照条件に従って UTF-8 の JSON を作る。教材の `schema_version` は整数 `1`。`blocks[].type` は用語をクリックできる `reading` または単一選択の `quiz` を指定する。文章、設問、選択肢、正解 ID、解説は JSON に入れ、表示と採点はランタイムに任せる。両方の表示を確認する場合は [教材例](examples/lesson.json) を使える。
3. `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" register /path/to/lesson.json` で検証と登録を行う。標準入力なら `register -` を使う。`invalid_input` が返ったら `error.field` と `error.message` を見て JSON を修正してから再登録する。
4. 成功時に返る `session_id` を会話に保持し、返された `url` を「教材を開く」というクリックできるリンクで学習者に渡す。回答は「回答を確定」、読み物は「読了にする」で保存される。学習者に、操作を終えたら会話で知らせてもらう。

## 保存した結果で会話を続ける

学習者から回答や読了の報告が来たら、対象の `session_id` で `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" result SESSION_ID` を実行する。対象が会話から分からない場合は「過去の教材や結果を探す」の手順で特定する。`answers` と `completed_reading_ids` を使って、保存された進捗に基づいて会話を続ける。

- `not_started` なら、学習画面を案内して保存ボタンを伝える。
- `in_progress` なら、確定済みの回答と読了だけをもとに説明し、残りは学習画面から続けてもらう。
- `completed` なら、誤答や読了記録を踏まえ、希望に応じて説明や復習を続ける。

設問文、選んだ選択肢の本文、正解や解説が必要なときは、`python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" result SESSION_ID --question QUESTION_ID` で該当する回答済みの問題を取得する。元の教材 JSON が会話にない場合も、`answers` の `question_id` から詳細を取得できる。復習ではつまずいた点を短く説明し、必要なら新しい `quiz` や `reading` の JSON を登録して表示し、新しいセッション ID を保持する。

## 過去の教材や結果を探す

1. 保存済みの教材をタイトルの一部と種類で探す。「前に解いたJOINのクイズを見せて」なら `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" search --title JOIN --kind quiz` を実行する。読み物なら `--kind reading` を使う。「さっき解いたクイズ」なら `--kind quiz --last-answered-since TIMESTAMP` を指定する。下限は会話の時刻を手掛かりに決め、オフセット付きの ISO 8601 日時を使う。
2. 過去の回答を探す場合は、`last_answered_at` があるか `has_undated_answers` が真の教材を候補にする。複数ならタイトルと最終回答日時を示し、同名の場合は登録日時や学習状態も添えて選んでもらう。読み物では最終学習日時を使う。日時が空の旧記録は「不明」と伝える。該当がなければタイトルの一部やテーマ、時期を確認する。ID の入力や以前の URL の提示は求めない。
3. 教材を選んだら `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" attempts MATERIAL_VERSION_ID` に検索結果の `material_version_id` を渡す。時刻で絞った場合は同じ `--last-answered-since` を使う。「前回の結果」や「前に解いたクイズ」では `answered_count > 0` の履歴から `last_answered_at` が最も新しい挑戦を選ぶ。未着手や読了だけの挑戦は除く。該当が一件なら日時が不明でも選べる。複数あり、旧記録の日時が不明などで順序を判断できない場合は、回答数や読了数、学習状態、分かる日時を添えて選んでもらう。
4. 読了記録を探す場合は `completed_reading_count > 0` の履歴を使う。複数あって対象が分からなければ進捗と最終学習日時を添えて確認する。対象の学習記録が見つからなければ、その旨を伝え、必要に応じて検索条件を確認する。
5. 選んだ履歴の `session_id` で `result SESSION_ID` を取得する。誤答は `answers` の `correct: false` を探し、各 `question_id` を `result SESSION_ID --question QUESTION_ID` に渡す。`choice_id` と `correct_choice_id` に対応する `choices` の本文を使い、設問、選んだ回答、正解、解説を伝える。「見せて」と頼まれたら、同じ履歴を `open SESSION_ID` で開くリンクも渡す。

## ライブラリを開く・再開する・再挑戦する

「学習ライブラリを開いて」なら `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" library` を実行し、返された `url` を「教材ライブラリを開く」というクリックできるリンクで渡す。

対象の挑戦が分かっている場合は `python3 "${CLAUDE_SKILL_DIR}/scripts/learning.py" open SESSION_ID` が返す現在の URL をリンクで渡す。教材だけが分かっている場合は検索結果の `continue_session_id` で進行中または未着手の挑戦を開ける。続けられる挑戦がなければ、ライブラリから履歴を見るか「もう一度」で始められる。同じ教材に最初から取り組む依頼では、選んだ教材の履歴にある `session_id` を `retry SESSION_ID` に渡し、返された新しい ID を会話に保持してリンクを渡す。`open`、`retry`、`library` は停止中のサーバーを起動する。

コマンド例、エラーからの復旧、通し検証は [操作例](references/usage.txt) を参照する。
