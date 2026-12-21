# 自然再現模試 v2.6 と nb09

基準は `v2.5/engine-foundation` の `7d7de518208dfb1913f3db2e3d4712ff2c63697f`。
既存ルート1の固定版・UI・リリース契約は維持する。新しい入口は
`denken3.engine_foundation.v26.route.generate`。返すのはメモリ上の非公開審査用候補
（`audit_pending`、`approval=False`）で、正式登録機能はない。問題・選択肢・根拠を含む
返り値を表示したり Git に保存したりしない。実過去問との照合、独立専門監査、法令時点、
権利、受験者による難度校正は別工程。

## 1. 編成

Python 3.12 と既存の requirements.lock / requirements-v25.lock を使用する。
`tools/prepare_v25_lcapy.py` のメタデータ専用 wheel は umask 022 で再現した。
`registry` は事前照合済みの Card を ID で引く辞書、`drafts` は nb09 の B 合格行。
`formulas` は後述の施設管理用 Source の辞書。理論は registry に空辞書を渡せる。
次はメモリ上で法規を編成する例。

```python
from denken3.engine_foundation.v26.route import generate
from denken3.engine_foundation.v26.trends import summarize, evaluate_holdout

split = summarize(reviewed_ledger, holdout_years={2026})
form = generate("law", seed=42, as_of=reference_date, registry=registry,
                drafts=approved_draft_rows, formulas=formulas, trends=split)
comparison = evaluate_holdout(form, split)
```

- 理論・電力の既定計算候補は既存ジェネレータのオフライン生成。呼出側が検算済み候補を
  渡す場合は `calculations` に同じ形式の信頼済みプロセス内データを渡す。
  `metadata` を渡すと登録した family だけを使用。値は (topic, difficulty, minutes)。
  未指定時は既存 workload の作業段階、未登録の A は与条件数、B は標準8分で推定。
  `previous` に先行回で使った family 名を渡すと再使用を禁止。1回ずつ編成する。
- 同一 family は1回、同一 topic は2問まで、隣接と理論問16→18の連続を禁止。
  序盤3問は basic、中盤は過半数を standard / stretch、最低1問を stretch、A 末尾3問に
  basic を残す。採点経路ごとに stretch は最大4問、推定所要時間は試験時間の75%以上、
  残り5分以上。調整可能な暫定仮説で、実測値や公式制約を意味しない。
- 理論は A14・必須 B2・選択 B2 の両経路、電力は A14・B3。各90分100点。
  電力 A は既定で知識10問、図表3問以上。調整用データがある場合は知識8問以上で
  分布に合わせる。電力 B は既存の疎行列検算を最低1問含む。
  法規は A10×6点、B の各欄は (6,7)、(6,7)、(7,7) で65分100点。
  各採点経路の正答位置数、同位置3連続、分野、類似衝突を制約する。充足不能や時間内の
  解なしは HOLD。FEASIBLE は最適性未証明。制約を自動緩和しない。
- `summarize` は過去問台帳の大問単位で subject、year（年度）、period、question_no、
  section、official、has_figure、確認済み kind（C 計算、K 知識、M 混合）を読む。
  `tools/specialist/build_past_exam_dataset.py` の出力は kind を補い、図表の有無を人手照合し、
  公式未照合・画像だけの仮行・重複を解決して渡す。別途 `written_rows(figures)` は既存の
  筆記作業量台帳に (科目、実施日 YYYYMMDD、問番号) → bool の照合済み図表記録を結合する。
  渡した座標だけを分母とする。未記録を図なしに補完しない。
  A 全体、序盤・中盤・終盤、B、全体に分け、同年度の上下期をまとめて分離。
  `assembly` は calibration のみを使い、holdout は編成後の差分検証専用。
  `evaluate_holdout` は掲載大問単位で候補の比率から検証分布を引く。理論の選択肢は両方数える。
- B 連鎖は厳密な (a) と解答肢に実際に表示した (a) をそれぞれ (b) に代入し、
  表示後5肢の同一の唯一最近傍を要求。既存計算の SI 接頭辞も再解釈する。
  新規 SVG と組合せ肢は審査用。ルート1の本番用2WAY解説付き資産には含めない。

## 2. nb09 の入力と検証

`colab/nb09_mock_v26_pipeline.ipynb` は単体で実行できる。Colab にアップロードし、
初回は DRY_RUN=True で全セルを実行する。この設定は一時ディレクトリと合成応答だけを使う。
GPU 実行は A100、DRY_RUN=False、MODEL は Qwen/Qwen2.5-14B-Instruct、
BF16、MICRO=2（余裕があれば4）、BATCH=100 から開始する。モデル配布元から重みを取得し、
推論はランタイム内。外部 AI API は使わない。REVISION は既定 main。再開時は同じ重みの
リビジョンを使う。AS_OF は出題時点に照合した版に合わせる。既定 2026-04-01 は
2027年試験の基準日確定を意味しない。

専用領域は `MyDrive/denken3_v4_colab_outputs/nb09_mock_v26/`。入力は UTF-8 JSONL。
`MODES` で A / B / AB を選択。コードセル2・3は knowledge.py と pipeline.py を内蔵し、
pytest で同期を確認する。非公開データをノートブックへ直接記入しない。

| 入力 | 必要なデータ | 通過条件 |
|---|---|---|
| inputs/calculations.jsonl | id、subject、stem。小問単位。正答・解説は渡さない | 許可した語尾・句読点以外の文字列、符号、数値列、単位、式を維持。別会話で条件・対象量・自然さも判定 |
| inputs/cards.jsonl | 下記の Card 1行につき1問を構成 | 原典と照合済みの選択肢と理由に限定。独立した2回の監査、重複・矛盾・一意性の検査を全て通過 |

Card は `knowledge.Card.model_json_schema()` で取得できる。列の追加は拒否する。

- id、subject（power / law）、domain、topic、minutes、difficulty（basic / standard / stretch）、
  mode（correct / incorrect / fill）、stems（事前確認済みの等価な設問候補。穴埋めは全角の「（　）」）、
  source、facts。電力の domain は hydro / thermal / substation / transmission / distribution / protection。
  法規 A は statutes / technical_standards。ID と topic は英数字・下線・ハイフンを使う。
- Source は kind（statute / interpretation / principle）、publication、locator（条項・表・頁）、
  version、as_of（YYYY-MM-DD）、excerpt、scope（条件と例外）、reviewer、status（verified）。
  照合者が責任をもって確定した入力だけを受け入れる。フラグ単独による原典の真正性証明はできない。
- facts は5～32個。各行に id、text、truth（正誤にかかわらず命題自体の真偽）、
  support（excerpt 内の連続した根拠箇所）、reason（この肢固有の理由）を持たせる。
  正解条件を満たす肢1個以上、満たさない肢4個以上が必要。自由文での事実追加を許可しない。
  出力は元カードのハッシュを参照する。カード原本は生成物と分離し、取込時にも再照合する。
- 法規 B の formulas は `diagrams.FORMULAS` の3キーごとに原理の Source を用意する。
  excerpt に登録済みの式を含める。単位・適用範囲を照合した原理台帳を使う。

各パスは別会話で直前の判定・推論を渡さない。同じローカルモデルを使うので、監査は
別モデルや専門家による承認とは区別する。合格品だけを `runs/{A,B}/<実行ハッシュ>/`
に JSONL 保存する。A は元入力ハッシュを添えた差分候補。
`route.calculation_rows(form)` から A の入力を取得できる。別途 `route.preview_rewrites(form, patches)`
は当該回の差分を照合し、元の候補を変更せずに再審査専用の控えを作る。
差分を反映した欄は旧検証を失効させる。B は元の Card 辞書と組にして
`generate` に渡す。各バッチで JSONL を先に確定し、最後に .done を書く。
入力・版・設定・コードを変更すると別の保存先になる。再開は同条件で全セルを実行し、
完了分は検証後にスキップする。破損時は停止する。中断した未完了バッチのみ再処理する。
