# v2.5 電力・法規の隔離スモーク
本体の既存ロック、採点、教材、配信、履歴は変更しない。忘却曲線・間隔反復は対象外。理論の合成検証は[専用ガイド](v25-theory-foundation.md)を参照。Pandapowerは合成系統の独立計算の出発点で、実設備の保護設定や法的適合、問題の承認を行わない。

## 開発環境
Python 3.12・Linux x86_64。既存lockと v2.5 追加依存を同じ新規venvに導入し、既存の本体環境には上書きしない。

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python tools/prepare_v25_lcapy.py --fetch /tmp/denken-v25-wheels
python -m pip install --require-hashes --only-binary=:all: --find-links /tmp/denken-v25-wheels -r requirements.lock -r requirements-v25.lock
python -m pip check
python -m playwright install chromium
python -m pytest -q tests tools --ignore=tools/ocr
(cd online && npm install --no-audit --no-fund && npm test)
```

Lcapy 1.26 の上流メタデータは Python 3.12 でも `importlib` パッケージを要求する。上記の準備コマンドは既存W5のピンに従い、標準ライブラリを上書きしないメタデータだけの wheel を別環境で再現・検証する。再利用時は `--fetch` を省略できる。

OCRのテストは numpy 1.26 固定の既存 `tools/ocr/requirements.lock` を使い、別venvで実施する。金銭が発生するAPIや教材データは不要。モバイル試験は合成データのみ、ネットワークを遮断し、360×780 CSS pxで白背景・横はみ出しを計測する。

## 決定表
`denken3.engine_foundation.rules.load_decision_table(Path(...))` はローカルの厳格なUTF-8 JSONを読む。形式定義は `schemas/decision-table.v1.json`、合成サンプルは `fixtures/engine_foundation/rules-law.synthetic.json`。ID重複・非数・順序比較の非数値・不明フィールドは保留でなく入力エラー。参照先をネットワークで取得せず、コード・数式文字列を実行しない。結果は候補／保留のみ。条文の正誤認定や配信承認はしない。

追加ロックの入力は `requirements-v25.txt`。解決時は既存requirements.lockとrequirements-r2.lockを制約として用い、既存のバージョンを変更しない。合成二母線の短絡は `inverse_y=False`（疎LU）を指定する。SciPy 1.17.0とpandapower 3.1.2の組合せで密行列の自動判定経路が独立Thevenin値と一致しなかったためで、試験の許容差は緩和していない。
