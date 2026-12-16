# v4 UI 設計・検証索引

従来版には [既存の本人版モバイル設計](personal-cbt-mobile.md) と [最終モバイルUI](final-cbt-ui.md) を参照する。ペースの隔離版には旧画面構造を要求せず、選定済みのペースの表示層を優先する。作問・検算・法規・採点・DBのみの変更には不要。

- **設計・変更** — 目的に沿う最初の画面、読み順、主要操作と状態。16件の導入判断は下表で確認し、外部資料は特定の疑問があるときだけ開く。
- **限定確認** — 対象画面の縦幅・横スクロール、数式や図表の欠けと拡大、タップ領域、通常文字と状態のコントラスト、色以外の状態表示、名前・フォーカス順を確認。必要なら既存の [モバイルテスト](../../tests/test_cbt_mobile.py) から該当ケースだけ選択する。既存環境に axe-core があれば自動検査を補助に使う。片手操作や画面読み上げは手動確認する。

## 追加資料：ペースの操作設計

[Emil Kowalski の設計資料](vendor/emilkowalski/README.md)（固定版、MIT）。UI 変更時のみ統合 Skill から必要な資料を指定して読む。上流の導入・実行手順は自動適用しない。

## 既存16件の調査結果

公開 README と優先対象の Skill・ライセンスを確認。下表のライセンスは上流の表示に基づく。この16件の文面・コード・画像は同梱せず、設計判断をリポジトリ内の1 Skill にまとめた。外部のインストーラー、実行ファイル、MCP は起動・導入していない。

|資料・ライセンス|採否|
|---|---|
|[Anthropic Frontend Design](https://github.com/anthropics/skills/tree/main/skills/frontend-design) · Skill の LICENSE.txt は Apache-2.0|目的・読み順・タイポグラフィの考え方を採用。汎用 Skill の重複を避ける。|
|[Gemini Frontend Design](https://github.com/google-gemini/demolab/tree/main/skills/gemini-frontend-design) · Apache-2.0|Agent Skills 形式を確認。最初の画面を用途に合わせる観点を統合。|
|[Impeccable](https://github.com/pbakaus/impeccable) · Apache-2.0|批評と確認項目を採用。Codex 対応の配布版は実行エンジンを伴うため導入を見送る。|
|[Hallmark](https://github.com/Nutlope/hallmark) · MIT|画面ごとに主目的を絞る観点を採用。テーマ、素材、外部画像ワークフローは対象外。|
|[Unslop](https://github.com/heydamir/unslop) · CC BY 4.0、Damir Sokolovsky|Codex 形式を確認。既存画面の装飾と密度をレビューする発想を参照。原文・素材の転載はなし。|
|[UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) · MIT|Codex 向け配置あり。汎用検索データと CLI は今回の限定用途には過剰。|
|[DESIGN.md](https://github.com/google-labs-code/design.md) · Apache-2.0|視覚仕様を独立文書に置く方針を採用。視覚仕様は [final-cbt-ui.md](final-cbt-ui.md) を参照。|
|[Stitch Skills](https://github.com/google-labs-code/stitch-skills) · Apache-2.0|Stitch連携は導入しない。ソースから色・余白・状態を抽出する手順は参考にする。|
|[Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) · Apache-2.0|互換性の疑問があるときだけ該当ガイドを参照。CLI は不要。|
|[Astryx](https://github.com/meta/astryx) · MIT|ネイティブ入力を維持。ラジオ群の状態と操作の違いのみ参照。|
|[Leonardo](https://github.com/adobe/leonardo) · Apache-2.0|コントラストを確認する手法を参照。配色生成ツールは不要。|
|[Lucide](https://github.com/lucide-icons/lucide) · ISC、一部 Feather 由来は MIT|現行アイコンを優先。追加時のみ対象アイコンのライセンスを確認。|
|[Radix Primitives](https://github.com/radix-ui/primitives) · MIT|フォーカス・キーボード操作の参考。既存 UI へ React 部品を追加する必要はない。|
|[Playwright MCP](https://github.com/microsoft/playwright-mcp) · Apache-2.0|既存の Playwright テストを優先。MCP は不要。|
|[Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) · BSD-3-Clause|必要時に既存の DevTools を使用。MCP は不要。|
|[axe-core](https://github.com/dequelabs/axe-core) · MPL-2.0、同梱依存に別ライセンスあり|既存環境にある場合のみ補助に使用。追加依存なし。|
