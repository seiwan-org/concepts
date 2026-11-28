# 構成ルールの検査（tools/lint_repo.py）とプランの検査（plans/lint_plans.py）
lint:
    uv run tools/lint_repo.py
    uv run plans/lint_plans.py plans

# knowledge/{分野}/topics.yaml から分野 README.md のトピック一覧を生成する
index:
    uv run tools/build_index.py
