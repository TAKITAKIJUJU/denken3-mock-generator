# denken3-mock-generator

電験三種総合学習システム v4（理論・電力・法規）。本人専用の「過去問そのまま」「オリジナル模試」CBTです。

**AI作業の入口**：まず [AGENTS.md](AGENTS.md) と、今回の作業に必要な [現行仕様・作業別参照](docs/design/v4-current-work.md) を確認。CP43継続は同文書のCP43節、固定引継ぎ、[C1〜C4台帳](docs/design/cp43-progress.md) を優先。旧工程資料は履歴・再現用です。

現行C4の解説コンパイルは既存Python3.12環境・固定ロックと requirements-cp43.txt を利用し、対象差分に応じ tests/test_cp43_compiler.py / online/cp43.test.mjs などを実行します。既存CP45を保全する隔離検証を先行し、公開条件・本番承認は別途確認。依存環境の入替えや旧setupスクリプトの無条件実行は不要です。

## Phase 0 技術試作の再現・旧再開手順（通常のCP43作業では不要）

監査済みの Codex Cloud 公開環境を選び、リポジトリのルートで実行します。依存は
`requirements.lock` のホイールハッシュで検証します。対応する環境は Linux x86_64、
Python 3.12、SQLite FTS5 trigram、システム Chromium です。

```bash
bash setup-phase0.sh
.venv/bin/python -m pytest -q
.venv/bin/python -m denken3 demo
.venv/bin/python -m denken3 resume
```

`demo` はレシピ2問、作問 JSON 2問、棄却確認1問を `jobs/phase0-r3/staging/` に
用意します。`resume` は `state.json` とローカルの検証結果を読み、必要な問題から
再開します。この旧試作では Dot または人が JSON を用意し、`python -m denken3 verify`
で診断を取得します。入力の修正には新しい問題 revision、固定試作の変更には別の模試ID
を使います。新しい試行には `--job` と `--output` で別のディレクトリを選べます。

- [Android 実機確認用HTML](output/phase0-r3.html) と [版・成果物ハッシュ](output/phase0-r3.json)
- [Gemini ブラインド監査用HTML](output/phase0-r3-blind.html)
- [r3 の専門監査結果、指摘の採否、Phase 1への移行条件](docs/phase0-r3-specialist-review.md)
- [Gemini Neon 監査への対応、受け渡し・再開手順](docs/phase0-blind-review.md)
- [r2 の追加品質監査と受け渡し手順](docs/phase0-quality-review.md)
- [初回の仕様適合性・既知の制約](docs/phase0-verification.md)

## ローカル原典

`python -m denken3 extract --help` で使用法を確認できます。PDFを手元で読み、
ページ番号・SHA-256・抽出座標・必要なページ画像を記録します。抽出結果は確認待ちとして
保存され、この状態を終了コード1で返します。確認待ちの構造化出題回は `index` で登録し、
`search` から検索します。所有PDFや未照合の出典を作問バンクに入れないでください。

## 配信基盤の旧開発前提

当時の Cloudflare 配信基盤で使用する独自ドメインは `tshr-admin.com`。

## 画像型PDFのOCR

合成スキャンで検証した隔離環境の選定理由、セットアップ、実測結果を
[OCR環境の記録](docs/ocr/README.md)にまとめています。

## 分野別原典カタログ

理論・電力・法規の共通構造、検証、取込、再開手順は [原典カタログ](docs/catalog/README.md) を参照。
Gemini Neon Task の分野別抽出には [抽出仕様](docs/catalog/gemini-extraction.md) を使用する。

## 正式仕様と現行の引き継ぎ

v4の担当・承認範囲・再開手順は [AGENTS.md](AGENTS.md) と [現行仕様・作業別参照](docs/design/v4-current-work.md) を優先。 [v4正式要件](docs/design/v4-requirements.md) は現在の優先順位と過去時点原本を保持する。以下のv3/Wave資料は作業別に必要な節だけ参照する。

[正式原本 v3.0 研究監査補足版](電験三種_模試自動生成_Codex実装原本_v3.0_研究監査補足版.txt)と
[v3.1 補足仕様](docs/design/2026-12-11-v3.1-supplement.md)を適用順に沿って参照する。
`job/source-catalog` の[非公開R2の実測・再開手順](docs/catalog/r2-backup.md#v31-初回チェックポイントの実測)と
[次期Wave計画](docs/design/next-wave-roadmap.md)で引き継ぐ。
