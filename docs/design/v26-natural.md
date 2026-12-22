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
  `previous` に先行回で使った family 名を渡すと再使用を禁止。複数回を同時に編成する場合は `generate_series` に count を渡す。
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
- 法規 B の formulas は `diagrams.FORMULAS` の対象系列ごとに原理の Source を用意する。
  従来の単回生成は `diagrams.ORIGINAL` の3キーを使用し、excerpt に登録式を含める。
  追加6系列は `law_pairs.RULES` の version、locator、formula をそれぞれ同名の版・参照箇所・excerpt に完全一致させる。
  [法規3回編成の適用範囲と検証記録](v26-law-series.md)を参照。

各パスは別会話で直前の判定・推論を渡さない。同じローカルモデルを使うので、監査は
別モデルや専門家による承認とは区別する。合格品だけを `runs/{A,B}/<実行ハッシュ>/`
に JSONL 保存する。A は元入力ハッシュを添えた差分候補。
`route.calculation_rows(form)` から A の入力を取得できる。別途 `route.preview_rewrites(form, patches)`
は当該回の差分を照合し、元の候補を変更せずに再審査専用の控えを作る。
差分を反映した欄は旧検証を失効させる。B は元の Card 辞書と組にして
`generate` に渡す。各バッチで JSONL を先に確定し、最後に .done を書く。
入力・版・設定・コードを変更すると別の保存先になる。再開は同条件で全セルを実行し、
完了分は検証後にスキップする。破損時は停止する。中断した未完了バッチのみ再処理する。

## 3. 検証記録と再開地点

基準 SHA は冒頭参照。変更範囲は `denken3/engine_foundation/v26/*.py`、
`tests/test_v26_engine.py`、`tests/test_v26_nb09.py`、`colab/nb09_mock_v26_pipeline.ipynb`、
`.gitignore`、本書。CPython 3.12.14、Node 24.22.3、Chromium を使用した。
既存テストは新規テストの作成前に収集し、新規分は最終コードで別途実行した。

| コマンド | 結果 |
|---|---|
| `python -m pytest -q tests tools/specialist` | 2,821成功、17スキップ、SWIG 非推奨警告3件。ルート1関連3ファイル15件を含む |
| `python -m pytest -q tests/test_catalog_backup.py` | requirements-r2.lock の依存を隔離追加し、クライアントはモックのまま23成功。上記スキップの5件を解消 |
| `python -m pytest -q tools/bank-foundation` | 38成功、サブテスト17成功 |
| OCR 専用環境で `python -m unittest discover -s tools/ocr` | 4成功。OCR モデルの取得や処理なし |
| `cd online && npm test` | 193成功、8スキップ。route1-release.test.mjs の2件を含む |
| `python -m pytest -q tests/test_v26_engine.py tests/test_v26_nb09.py` | 32成功、SWIG 非推奨警告3件。ノートブック全コードセルの構文・CPU 実行を含む |

重複を除く Python 合計は既存2,868成功、新規32成功、12スキップ。
Python の残りは非公開電力素材・台帳、Node は非公開の受入 fixture を必要とする。
ブラウザ・統合試験はローカルの隔離環境。実サービス操作なし。
新規 SVG 9種×12件の幅320pxでの文字領域を 360×780 の Chromium で確認し、枠外・文字同士の重なり0件。
法規の合成編成は seed 0～19 で検証。B の3系列で正答位置候補が重なり5回不成立だったため、
5候補ごとに各位置を網羅し系列ごとに (b) の位置をずらした。再試行で20回すべて成立。
nbformat 5.10.4 でノートブック7セルの形式を検証した。

法規の見出しサンプルは e-Gov 電気事業法 `339AC0000000170_20250606_505AC0000000044`
の本則を2026-04-01指定で確認。電技解釈 PDF は直接取得が HTTP 403 だったため、
既存 law_facility の表15-1、17-1に対応する検証用命題で試験し、今回の原典再照合は保留。
法規 B は数式を限定した合成原理台帳。実際の問題、正答、解説、原典ファイルは収録していない。
次工程は照合済み私有入力を用意して上記手順で Colab 上の推論・監査を実行すること。
GPU 実行、実台帳による分布の評価、専門監査、正式な試験用バンクの作成は未実施。

## 4. 本人専用配信契約と法規カード入稿

新規の v2.6 配信は `OWNER_NATURAL_V26_RELEASES` がない限り無効。既存の
`OWNER_NATURAL_MOCK_RELEASES` と `cbt/route1-owner/v1/` は流用しない。
新しいカタログ・科目・採点規則・期限を固定する許可情報と配信パケットは
`cbt/v26-owner/v1/<SHA-256>` に分離する。対応科目ごとに1～12回を設定できる。
法規は A10問×6点、B3問6小問、16採点欄・65分・100点。理論・電力は既存回と
区別して4回目以降の表示番号を使う。既定は追加。レビュー入力で
`replacesRoute1: ["theory", "power"]` のように対象を明記すると、
一覧には目録と許可を照合した新配信がある科目の旧回を新規一覧から外す。
差替フラグは、全パケットを実ストレージから読み戻してSHA-256を照合し、
追加状態で全回の開始・提出・復習が通ってから設定する。目録だけでは
全パケットの実ストレージ配置を保証しない。旧回の許可は維持するため、
開始済みのルート1旧回は引き続き旧版で開ける。v2.6自身の許可ピンの差替・失効は
旧v2.6受験の閲覧に影響するため、運用では初回のピンと期限を保護する。
問題・正答・解説を含む実データや許可設定を
Git に入れない。既存の認証・本人履歴ID・過去問データは変更しない。

`online/v26-personal-build.mjs` は Git 管理外で動くオフライン変換・読戻し検証用。
固定した本人用カタログ、UTF-8 の科目別出力（たとえば
`{"law":[...]}`）、個人利用と内容のピンを記した別のレビュー情報、期限、
未使用の出力先を受け付ける。レビュー情報は `scope: "owner-personal-only"`、
私有入力の正確な SHA-256 を示す `sourceSha256` を指定する。別途原典・検算・2WAYの
確認記録を保管する。数値だけの五肢は、解答位置を照合した昇順の表示版を
用意してから編成する（配信時に黙って並び替えない）。ツールは独立審査の真正性や
実試験の難度を証明せず、本番接続・デプロイもしない。全小問の解説・
配点・出題順・SVGの表示語彙は配信前に再検証し、欠落を従来解説に置き換えない。

### 法規A：電技省令／解釈の新規カード

- Card（1行1件、追加フィールド不可）: `id`, `subject: "law"`,
  `domain: "technical_standards"`, `topic`, `minutes`（整数1～10）,
  `difficulty`（`basic` / `standard` / `stretch`）,
  `mode`（`correct` / `incorrect` / `fill`）,
  `stems`（1～12件、穴埋めは全角の「（　）」）, `source`, `facts`。
  `id` と `topic` は英数字・ハイフン・下線。最低2件は別の ID・論点とする。
- Source: `kind: "interpretation"`, `publication`（経産省の資料名と出典）,
  `locator`（解釈の条・項・号・表／図。対応するe-Gov省令の参照箇所も明記）,
  `version`（版・改正識別子または発行日）, `as_of: "2026-04-01"`,
  `excerpt`（照合した原典の該当箇所）, `scope`（設備・電圧区分・適用条件・
  例外・経過措置）, `reviewer`（照合者）, `status: "verified"`。
  現行の `technical_standards` は解釈を要求するため、e-Govの省令本文だけを
  `interpretation` と偽装しない。対応する解釈が未確定なら HOLD。
- Fact（5～32件）: `id`, `text`, `truth`（設問の指示とは別の、
  命題自体の真偽）, `support`（`excerpt` 内の連続した原典文字列）,
  `reason`（その肢固有の正誤理由）。選ばれる真偽の肢が1件以上、
  選ばれない真偽の肢が4件以上。2WAY用の誤文訂正はカードに列を増やさず、
  `route.generate(..., knowledge_corrections={card_id:{false_fact_id: corrected_text}})`
  の別入力で渡す。実際に選ばれた全誤文に対応する訂正を原典に照合する。
- Cardが通るだけでは採用しない。五肢構成の Draft に対して独立の根拠・理由確認を
  行い、`knowledge.validate` で根拠のハッシュを再拘束する。日付はこの入力設定であり、
  2027年試験の適用日確定ではない。
