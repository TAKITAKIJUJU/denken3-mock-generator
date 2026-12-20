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

## Checkpoint 3 完了

Checkpoint 2 は `3e2a7661f3e2e448c7aaaa2f7d2efb5d256c3104`。同期先 `c78e9864a68f43853c00bac697dda385b61ce2bf` の差分はNB08のみ。NB04は現行コードで123経路の形式を再検証し、既報113件と警告62件の経路を照合。未実施のモデル評価10件は未確定。

- Python は初回2,815合格、非公開カタログからテスト用に抽出した入力で残り12件合格。合算2,827合格、失敗・未実行0。追加のDot用7件を含む関連70件合格。Chromium 360×780で4モードの入口、白背景、横方向のはみ出しなしを確認。
- Node／Miniflare は184合格、切替互換1件を追加確認、合算185合格・失敗0・未実行6。V25_INTEGRATED_C_INPUTS と V25_THEORY_EXPANSION 未配置による6件のSKIPは依頼者承認済み。

### 非公開原本が揃った場合の任意の再実行

統合入力ディレクトリには base.json、modules.json、各科目（theory、power、law）の科目名.json と科目名-exam.json を配置。理論の拡張25件はこの版に対応するものを使用。下記のテストは原本を公開せず、結果件数だけを確認する。

```bash
set -euo pipefail
git switch v2.5/engine-foundation
git fetch origin
git pull --rebase origin v2.5/engine-foundation
export V25_INTEGRATED_C_INPUTS="${V25_INTEGRATED_C_INPUTS:?}"
export V25_THEORY_EXPANSION="${V25_THEORY_EXPANSION:?}"
export V25_THEORY_EXPANSION_SHA256="${V25_THEORY_EXPANSION_SHA256:?}"
node --test --test-reporter=tap online/v25-{integrated-c,expanded-c-guards}.test.mjs |
  awk '/^# (tests|pass|fail|skipped|cancelled) /{print} /^# pass 6$/{ok=1} END{exit !ok}'
```

## Phase 2B（Dot）用コマンド

Checkpoint 3 完了後に限り、過去問傾向の自然再現模試を理論3回・電力3回まとめて新規編成する。非公開の隔離審査用。受験者向け公開・承認・デプロイは含まない。

1. Git外の非公開フォルダを DOT_INPUT とする。theory/ と power/ にそれぞれ stock.json、usage.json、checkpoint.json、structure.json、plan.json、fixed.json、objects/ を用意する。照合ZIP単独では不足する。Colab提案や合成テストの承認資料を使わない。
2. stock.json は `{"items":[...],"targets":[...]}`。unified_adapters が実教材から読み取った UnifiedItem と、今回の順に並べた Target 3件を dataclasses.asdict でJSON化する。objects/ には各 content_sha256 をファイル名とした .json を配置。過去問そのままは大問行（固定版は原バイト）、年度別過去問改変模試は row を含む項目、独自作成分は大問グループを使用。計算・解説の独立照合と権利確認は入力確定前に行う。
3. [編成契約](design/v25-mixed-assembly.md)の用途承認、途中手順、構造、編成計画、固定原本をそれぞれ独立に入手。fixed.json は forms が空配列。plan.json は全3回 fixed が null、新しい版・出自別件数・対象回のダイジェストを明示。既存回の固定や再利用は不可。
4. DOT_INPUT/pins.json は theory と power をキーとし、各値は stock、usage、checkpoint、structure、plan、fixed の6キーから各原本バイトのSHA-256への対応表。別経路で照合済みの一覧自体のSHA-256を DOT_PIN に設定。入力から自己発行しない。DOT_OUTPUT は Git外の所有者専用ディレクトリ内の未使用ファイル名。

```bash
set -euo pipefail
umask 077
git log -1 --format=%H -- docs/phase2a_handoff_status.md
python -m pytest -q --tb=no tests/test_phase2a_dot.py tests/test_phase2a_mutations.py tests/test_v25_mixed_assembly.py
python -m tools.phase2a_dot generate "${DOT_INPUT:?}" "${DOT_PIN:?}" "${DOT_OUTPUT:?}"
python -m tools.phase2a_dot verify "$DOT_INPUT" "$DOT_PIN" "$DOT_OUTPUT"
```

理論18大問×3・電力17大問×3の出自、版、系列非共有、解法衝突、構造帯域、採点ルート、電力の疎行列検証、意図的HOLDと原本照合を確認。両科目の合格と一時ファイルの読戻し検証後に限り、指定先に所有者限定の単一JSONを作成。既存ファイルは上書きしない。片方でも不合格なら停止。成功表示は `PASS theory=3 power=3 approval=false`。出力は非公開の原本を含むためGit・ログに載せない。
