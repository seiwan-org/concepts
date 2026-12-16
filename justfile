# 構成ルールの検査（tools/lint_repo.py）とプランの検査（plans/lint_plans.py）
lint:
    uv run tools/lint_repo.py
    uv run plans/lint_plans.py plans

# knowledge/curriculum.yaml（ルートの learning/curriculum.yaml の生成コピー）から knowledge・分野・単元の README の一覧を生成する
index:
    uv run tools/build_index.py

# Markdown 中の Mermaid を PNG にして文法エラーと形の崩れを検査する（.claude/skills/diagram/SKILL.md）
mermaid *args:
    uv run .claude/skills/diagram/scripts/check_mermaid.py {{args}}
