# Phase 2A 引き継ぎ

## Checkpoint 1 完了

基点 `0bbcf8f312c8042f9f66571e38eb83a818cccf50`。関連テスト245件合格。照合パックは外部・内部SHA一致、理論579・電力539。各保存コミットのSHAは次の保存時に追記する。最新は下記のgit logで取得する。

|入力|独立監査と採否|
|---|---|
|NB01|保留。固定元bcb68deから制約コードの差分は0。solve_mixedを使うが候補は合成で実在庫と異なる。1件UNKNOWN。4並列は再試験のみ。両科目の1対1対1は解の事後評価で、目的関数変更の根拠なし。|
|NB02|範囲・誤答規則は保留。欠陥注入6種を6件検出。途中式は再構成して照合。表示値の既存判定は2%以下を保留し、提案の2%未満への緩和は見送り。既存の過去問の数値のみの5肢442欄中25欄が2%未満を含むため遡及適用しない。opamp_noninv:iinはHOLD。|
|NB03|警告限定。実座標と照合した理論17組は6系列・10参照先で同一トピック16組、電力14組は5系列・7参照先で同一トピック14組。自己生成した評価対から自動除外の性能は確定できない。|
|NB04|監査メタデータ合格。full指定でも途中保存113/123、残10。Stage A不一致62件は警告。28ルート改善後の計算・2WAY回帰で再現した明確な欠陥は0。未評価分と文章品質の一括承認は保留。|

NB01〜03の厳格なgovernance検査は不合格。manifestにgovernanceがなく、提案8件の監査者は日付付き表記。原本と判定を保持し、取り込み対象から除外した。別途、全提案の出典・自動適用禁止・再試験要求を確認した。

## Checkpoint 2 完了

Checkpoint 1 は `3a9696974ca596224a7ef7da369352fca9713075`。本体に採用できる提案は0件。現行の1並列を維持し、画面表記はPhase 1の正式名称に同期。関連63件・画面9件合格。

未使用シード45137931・45137937・45137943で合成在庫の投入順と位置を変更。3回一括編成の実測中央値（秒）は以下の通り。

|科目|変更前1並列|試験のみ4並列|確定後1並列|
|---|---:|---:|---:|
|理論|0.1803|0.0879|0.1799|
|電力|0.1126|0.0675|0.1319|

各条件で本試験由来の構造帯域に18/18回・6/6組が適合、組内系列共有0。比較間で制約モデル一致、前後の採用キー順も一致。計算は編成とは別に両科目計183欄を再検算して欠陥0、意図的HOLD解除0/3。実在庫の速度・難度・承認は未確定。4並列は合成データの速度だけでは採用しない。

## 残タスクと再開

Checkpoint 3で全回帰とDot手順を確定する。私有作業先のNB01〜04直下にfullの各ファイルを置き、PACKを照合ZIPのパスとする。

```bash
git switch v2.5/engine-foundation
git log -1 --format=%H -- docs/phase2a_handoff_status.md
for n in NB01 NB02 NB03 NB04; do
  python tools/audit_colab_proposals.py "$PRIVATE/$n" --require "$n" --json-out "$PRIVATE/$n.json" --md-out "$PRIVATE/$n.md" || echo "$n HOLD"
done
python -m tools.phase2a_review "$PRIVATE" "$PACK"
python -m pytest -q tests/test_phase2a_mutations.py tests/test_audit_colab_proposals.py tests/test_v25_*2way*.py tests/test_v25_mixed_assembly.py tests/test_phase2a_retest.py
```
