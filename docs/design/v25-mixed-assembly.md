# 過去問傾向の自然再現模試：隔離編成API

`denken3.engine_foundation.mixed_assembly.solve_mixed` が扱うのは、理論または電力の表示大問からなる **合計3〜5回** の構造計画だけ。教材登録、出典間の権利移転、既存3モードや固定済み回の変更は行わない。公式筆記の構造帯は編集上の歪み防止であり、CBTの実測難易度・再出題率の保証ではない。

## 入力と信頼境界

- 3種の既存読み取り専用アダプタで得た実教材の `UnifiedItem` と、回順に並んだ `natural_multiform.Target`。実教材そのものをGitへ入れる必要はない。
- 混合用途の承認 `mixed-use/v1`、途中手順の独立注釈 `mixed-checkpoint-review/v1`、構造分類 `exam-shape/v1` は別文書。いずれも選別前の入力全体を覆い、当該版の教材ハッシュへ結び付くこと。用途限定の従来承認を流用しない。途中手順がない場合も、確認済みの「なし」を明示する。
- 別々に確定させる二つの文書は以下の通り。`mixed-fixed-portfolio/v1` は固定時点の発行元からピンを得る。`mixed-assembly-plan/v1` は今回の編成指示。新しい計画の作成者が固定原本・期待ハッシュを作り直してはならない。

| 文書 | 必須フィールド |
|---|---|
| 固定原本 | `schema, subject, forms`。先頭から保持する回ごとに `{sitting, version, fixed}`。固定がなければ正当に確認された空配列。 |
| 編成計画 | `schema, subject, forms`。全回に `{sitting, version, target_sha256, origins, fixed}`。sittingは一意。 |
| fixed | 既存の表示順の `[{key, binding_sha256}, ...]` 。新規回の計画では `null` 。固定原本と計画の全固定行が一致する必要がある。 |
| target_sha256 | `target_digest(target)` 。対象回名、A/B出題種別、理論の選択Bを含むB配置に結び付く。 |
| origins | `past, annual, original` の各表示大問数（非負整数）。1回分に合計し、全ポートフォリオで3出自を使う。実証されていない混合率を自動設定しない。 |

資料ピンはUTF-8 JSON**原バイト**のSHA-256。受信したファイル自身から算出した値だけを期待値として渡しても、承認・原本性は確認できない。このAPIは信頼された承認や現物レビューを発行しない。合成テストで発行したピンを実在庫に適用しない。

## 手順

```python
from denken3.engine_foundation.mixed_assembly import solve_mixed

result = solve_mixed(
    adapted_items, ordered_targets, subject="power",
    usage_bytes=use, usage_pin=trusted_use_sha,
    checkpoint_bytes=steps, checkpoint_pin=trusted_step_sha,
    structure_bytes=shapes, structure_pin=trusted_shape_sha,
    fixed_bytes=fixed, fixed_pin=archived_independent_fixed_sha,
    plan_bytes=plan, plan_pin=trusted_plan_sha,
    max_seconds=45, require_power_sparse=True,
)
```

同じCP-SAT選択変数に、全回横断の系列・版・公式原典座標・解法指紋/途中手順衝突、回別出自数、回別および全体の構造帯、出題／解答位置、固定順を課す。理論は問17・18の**両方**を構造分布に含め、採点用の各ルートを別に保持する。編成後にも原本束縛・順・出自・重複・構造帯を照合する。固定済み回に重複があればそのままHOLDし、自動修復・取り替えは行わない。

壊れた証跡は `ValueError`。不能・未解決・時間切れ・不一致の結果には採用できる回を返さない。`FEASIBLE` でも `approval=False`：返すのは回別の版・順・教材束縛・出自数をもつ隔離計画だけ。元PDFとの照合、実在庫の使用承認、受験者による難易度・所要時間実測は別工程。
