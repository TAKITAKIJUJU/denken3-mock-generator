# Phase 0a・0b 追加品質監査

2026-12-10 UTC。監査対象は `79d82c5`。正式仕様書 v3.0 研究監査補足版の
D1・D3〜D6、A1・A4〜A7、初回実装タスクBを適用した。実行環境の設定版は
最新公開版と一致した。Python 3.12.14、Chromium 156.0.8078.79、固定パッケージを使用。

## 再現と修正

| 検証対象 | 結果 |
|---|---|
| 二重表現の再現 | 旧版で `text` と数値・単位を同時設定すると、機械検証は監査待ちまで進み、HTML用データには別の文字列が出た |
| 数値の表示・検算 | 数値肢は `value` と `unit`、記述肢は `text` のみ。読み込み時に混在・欠損を拒否し、検証前に変更されたオブジェクトも棄却する。選択肢検証、Android用HTML、ブラインドHTMLで表示丸めを共有。mAへの換算を含め、両HTMLの全数値肢と検証用表示値の一致をPlaywrightで照合した |
| 品質ゲート | 混在入力や余分な単位、誤った参照、固定版と合わない内容を棄却または保留し、出力に混ぜない |
| 監査失効・固定版 | 問題文、選択肢順、図、問題revision、採点規則、チェッカー版を変更した場合の再確認を強制する。変更されたHTML・ブラインドHTML・マニフェストはいずれも上書きしない。外部監査の取り込み時に固定定義と入力ハッシュも照合する。旧 `phase0-r1` のファイルを保存したまま `phase0-r2` を作成した |
| 出典情報 | 未照合の公式正答・同一性の主張、無効な科目・確認状態、既存IDや出題回の衝突を拒否する。競合時に旧索引が残ることと、画像・キャッシュ出力で元PDFを上書きしないことを確認した |

- [旧版の再現ログ](logs/quality-regression-baseline.log)
- [生成・再開ログ](logs/quality-build.log)
- [全73件のテストログ](logs/quality-tests.log)（既存46件、新規27件）

## Gemini ブラインド監査

[ブラインド監査用HTML](../output/phase0-r2-blind.html) のみをGeminiの新規会話に渡す。
各問を独立に解き、問題成立・唯一性・図と条件の整合・選択肢の曖昧さを確認する。
返却JSONは1大問ずつ保存し、`question`、画面に記載された `audit_input_hash`、
小問順で選択肢番号を並べた `independent_answer`、`reasoning`、`defects`、
`confidence`（`low`・`medium`・`high`）を含める。

```bash
.venv/bin/python -m denken3 audit-record output/phase0-r2.json reply.json review.json
```

## Android 実機確認と再開

[Android確認用HTML](../output/phase0-r2.html) をダウンロードし、Androidのファイル管理アプリ
からブラウザーで開く。機内モードで、回路図・数式・選択肢の表示、B候補切替、
採点・解説、再度開いた時の回答の扱いを確認する。端末・OS・アプリの版、開き方
（`file://` または `content://`）、観察した結果を記録する。

再開は [README](../README.md) の環境構築後に `python -m denken3 resume`。
Gemini監査、Android実機、公式原典と対象回の配点照合は未実施。今回のブラウザ検証は
Cloud Chromium の幅エミュレーションで行った。Cloud の `file://` 管理制約は継続。
Phase 1 の量産、本番登録、Cloudflare デプロイは行っていない。
