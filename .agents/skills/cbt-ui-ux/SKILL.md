---
name: cbt-ui-ux
description: Design or review the Denken3 v4 CBT web UI, mobile layouts, interactions, visual presentation, and accessibility. Use only for UI/UX changes or reviews. Skip question generation, mathematical verification, law data, grading, and database-only tasks.
---

# 電験三種 v4 UI/UX

1. 対象画面と既存の操作を確認し、[UI設計・検証索引](../../../docs/design/ui-ux-index.md)の該当箇所だけ読む。
2. AQUOS R6 / Android Brave の縦画面を優先する。白背景で、片手で主要操作に届くようにする。ダークモードは追加しない。日本語、数式、回路図、表を長時間読める余白と文字サイズを確保する。
3. 最初の画面で学習の主操作が見えるようにし、見出し・色・動きは状態や操作を伝えるために使う。装飾バッジ、汎用カードの反復、過剰なグラデーション、業務画面風の密集を避ける。
4. 既存の保存・再開・復習、図の拡大、戻る操作を変更箇所で維持する。UIの仕様は業務ロジックと分け、CSPと外部CDN非依存を維持する。配色やコンポーネントを確定する際は Dots の成果と照合する。
5. 変更画面の狭幅と縦画面、操作対象の状態、キーボードとフォーカスを確認する。必要な場合だけ既存のブラウザテストや axe-core を使う。実機を使えない場合はエミュレーションと明記する。
6. ペースの仕上げでは旧画面ではなく選定済みの白・コバルトの表示層を基準にする。資料は [Emil 参照ガイド](../../../docs/design/vendor/emilkowalski/README.md) から該当箇所だけ明示的に読む。操作を遮らず、押した反応と選択確定を区別する。高頻度の設問移動、入力、時計、図式やキーボード操作に演出を付けない。
7. 同一の合成画面を実寸で前後比較し、外観・操作・教材の読みやすさを分けて批評する。実受験画面は隔離環境で動作確認し、アクセス情報・教材・答案を記録に含めない。
