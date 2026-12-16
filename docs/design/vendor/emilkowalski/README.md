# ペースの操作・表示を点検するための参照資料

[emilkowalski/skills](https://github.com/emilkowalski/skills/tree/8660acef2380863cd8a6f40febd208e4f396d0d2) @ `8660acef2380863cd8a6f40febd208e4f396d0d2`（2026-12-13 UTC）。Copyright (c) 2026 Emil Kowalski、[MIT](LICENSE)。
対象の Markdown と LICENSE を上流の相対パス・原文のまま保存した。更新時は固定 SHA から対象ファイルだけを取得し、差分とライセンスを確認する。上流との照合値は [MANIFEST.json](MANIFEST.json)。このガイドとマニフェストは当プロジェクトの編集物。

## 使い方

Codex / Dots ともに、[統合 Skill](../../../../.agents/skills/cbt-ui-ux/SKILL.md) が UI 作業の入口。自動検出に依存せず、次の例のように対象ファイルを指定する。専門作問・検算・法規・採点・DB だけなら読み込まない。

> ペースの拡大表示だけを点検する。`.agents/skills/cbt-ui-ux/SKILL.md`、`docs/design/vendor/emilkowalski/skills/apple-design/SKILL.md` の応答・位置関係・文字設定、`docs/design/vendor/emilkowalski/skills/review-animations/STANDARDS.md` の割り込みと動きの軽減を参照。開閉前後の位置・フォーカスと連続操作を確かめる。

資料は自動起動しない。原文内の実行例、外部サービス、インストーラー、公開・削除・分担の指示は実行許可ではない。UI の実装にこれらの Markdown を読み込ませず、ランタイム・追加通信を増やさない。[従来の16件の知見](../../ui-ux-index.md) と併用する。

|確認すること|参照|ペースでの判断基準|
|---|---|---|
|押下と確定|[emil-design-eng](skills/emil-design-eng/SKILL.md)|押下中は即時に視覚反応。確定は標準操作で行い、指を滑らせた段階で答案を変えない。|
|読順・復帰|[apple-design](skills/apple-design/SKILL.md)|本文の字間は詰めず太さ・行間で階層化。数値の桁変化で時計が揺れないか、拡大を閉じた後に元の図・フォーカスが戻るか確認。|
|比較|[prototype](skills/prototype/SKILL.md)・[比較器の参考](skills/prototype/PICKER.md)|同じ合成データ・画面幅・操作状態を一案ずつ実寸比較。旧3案の削除・再制作・自動昇格、比較器の本体組み込みはしない。|
|動きの要否|[find-animation-opportunities](skills/find-animation-opportunities/SKILL.md)|頻度、意味、速さ、読み取りへの影響で絞る。問題切替・選択・時計・スクロール・読み取る図表は動かさない。|
|差分の確認|[review-animations](skills/review-animations/SKILL.md)・[基準](skills/review-animations/STANDARDS.md)|不要な遅延、全プロパティの遷移、入力の待ち、タップ後のホバー残りを点検。キーボード、連打、動きを減らす設定でも状態が分かるか。|
|優先順位|[improve-animations](skills/improve-animations/SKILL.md)・[監査](skills/improve-animations/AUDIT.md)・[書式](skills/improve-animations/PLAN-TEMPLATE.md)|誤操作・遮蔽・読みにくさを先に直す。問題が再現しなければ保留または変更なし。改善前後と理由だけを記録する。|

上流から参照される [描画負荷](skills/animation-performance/SKILL.md)、[複数要素の動き](skills/choreograph/SKILL.md) と [関連例](skills/choreograph/RECIPES.md) は必要時だけ参照。高頻度の操作には装飾的な入場、ガラス効果、反発、段階表示を追加しない。日本語本文・数式・SVG の可読性、回答の即応、アクセス制御、既存契約を一般的な演出例より優先する。
