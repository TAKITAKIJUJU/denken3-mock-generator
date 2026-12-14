# 補足数式 IR / 監査差分 A1

**構文と型の受領のみ。** 原本・レシピを移行しない。`Draft` は従来の
`production-ir/2`、拡張が必要なときだけ `DraftV3`（`production-ir/3`）。
`ir.validate(draft, bound)` は事前に bind した候補との形式検査。
JSON Schemaだけでは桁数・参照・ソート・深さ・証跡は保証しない。
任意式の解釈・評価はなく、受領後も HOLD。

## v3 の記述

- `quantities` は従来の symbol/unit/value に加え symbol/unit/rect（未知量は rect=null）。
  `Rect` は real, imag の両成分を持つ。各成分・実定数 decimal は符号なし又は負号、
  整数部1〜16桁、小数部は任意で1〜12桁、指数記法なし。ref は宣言済みの記号のみ。
- `phasor` は必須。非フェーザだけの場合は明示 null。フェーザ使用時は
  `magnitude` が rms/peak、`sign` が +jwt/-jwt の一組を文書全体で使う。
  混用や非フェーザ宣言の誤りは意味検算まで保留。
- `ExpressionV3`: ref / decimal / Rect を葉に、add/sub/mul/div は left, right。
  pow は base と整数 exponent（−12〜12）。sqrt/exp は実数 arg、
  log は実数 argument と文字列 base（e が自然対数、ほか 2/10）。
  sin/cos は角度 angle と unit="rad" が必須。度の量は unit="deg" とし、
  参照または十進定数を deg_to_rad の arg に明示してから計算。
  ラジアン量は unit="rad"。他の単位文字列の意味や次元は未検証。
- 複素数は直交形式のみ。四則と整数べきは複素性を伝播。conj は保持、
  re/im/abs は実数へ射影（いずれも arg）。虚部ゼロでも複素数の大小比較を
  認めない。複素関数の分岐は未対応。型の深さ24・各式は根0から深さ8まで、
  制約の左右合計1,024ノードまで。共有部分も出現ごとに数える。
- 数値評価、平方根・対数の定義域、ゼロ除算、べきの特異点、丸め・単位、
  フェーザの物理的意味、問題文との整合性は **未実装**。構文成功はこれらの
  肯定ではなく、独立検算と専門審査を保留。新規経路や承認処理の追加なし。

## 受領と再現

v3 は [厳格処理](strict.md) 専用。全段に `production-strict-policy/2`
（`StrictPolicyV2`）を指定する。旧欄に加え、信頼側で事前確認した
`contract_sha256` が必須。`pipeline.contract_digest()` は実装・生成スキーマ等の
**測定値**。検査時にその値をその場で期待値とせず、別管理の信頼済み版と照合。
実行環境と検証器のピンも別管理する。v2 の旧ポリシー・原バイトは書き換えず、
契約変更前のキャッシュを再利用しない。自動再封印なし。新旧とも
Visible/Teachingの分離を保ち、審査待ちを超えない。

`tools/bank-foundation` から、Python 3.12.16、合成のみ。
下記33件合格（新規8・既存25、失敗・スキップなし）。
jsonschema 4.26.0 は開発時の形状確認のみ。ない環境では該当検査は SKIP。
追加の実行時依存なし。実教材・専門演算・端末・本番試験は対象外。

```sh
python -B -m unittest stage2.production.test_math_ir stage2.production.test_production stage2.production.test_evidence_purpose stage2.production.test_strict_evidence
python -B -m stage2.production.ir | python -B -m json.tool | cmp - stage2/production/production.schema.json
(cd stage2/production && sha256sum -c SHA256SUMS)
```
