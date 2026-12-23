# Finger_Input

- A は basement、B は keyboard、C は mouse で開発し、main への統合は PR で行う。既存の履歴と未コミット変更を保護する。
- 共通 API を変更する際は docs/interface.md とテストを同期し、互換性への影響と理由を明記する。
- 自動テストと通常のサンプルでは Recorder を使い、実機入力を送らない。
- Commit、Push、PR 作成、Merge はそれぞれ明示的に指示された場合のみ実行する。

## Commit

Git 差分を確認し、無関係な変更を分離する。Conventional Commits の `type(scope): summary` 形式で feat / fix / refactor / docs / test / perf / chore を使い分ける。原則英語、先頭行は72文字以内を目安に、具体的な変更を簡潔に記す。理由の補足が必要な場合のみ本文を書く。メッセージを求められたらメッセージのみを独立したコードブロックで提示する。

## Pull Request とレビュー

対象ブランチとの差分を確認する。推測、曖昧な表現、冗長な説明を避ける。PR Title と PR Description は個別のコードブロックで提示する。タイトルは原則英語で目的を簡潔に示し、必要に応じて Conventional Commits を使用する。本文は GitHub 用 Markdown で以下の順に記載する。

1. Summary — 概要
2. Motivation — 必要性
3. Changes — 具体的な変更
4. Testing — 実行したテストと結果。未実施を成功扱いしない
5. Risks / Limitations — リスク、影響範囲、未確認事項

レビューは重大な問題を優先し、具体的な箇所、根拠、原因と影響、可能なら修正案を示す。
