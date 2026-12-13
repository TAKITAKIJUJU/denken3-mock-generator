# 電験三種総合学習システム v4 工程2 進捗台帳

**最新判定　隔離実装PASS／実教材供給HOLD／本番稼働未実施**

- 監査専用枝は `job/v4-phase2-audit`。固定起点は `4b75aa9cb64c307f43a6bd1b5eece887a23cbb02`。最終実行コードは `7ecd027d36a25fab65b614188bc048dd138de370`。
- Python 425件、Workers／Node 32件。全件合格・両終了0。欠陥の再現、修正、条件別の判定、計測値は [工程2 独立品質監査](v4-phase2-independent-audit.md)。
- 更新前の未開始計画、演習探索の打切り、計画ジョブ上限を修正。実教材供給は権利・独立専門承認・実原典照合を待つ。Android実機、実D1/R2、運用鍵は未検証。工程3は未着手。

## Checkpoint 1 当時の状態（履歴）

- **当時の工程状態**: **進行中（Checkpoint 1：起点検証・棚卸し・工程2契約/分析算式/受入仕様の確定、実装着手）**
  - **隔離機能受入**: 未完了（これから P2-A〜P2-F / P2-01〜P2-14 を実装・検証）
  - **実教材供給判定**: **HOLD**（実原典DB/非公開R2未接続、独立専門承認・実公開権利証跡は0件。自己承認およびテスト鍵の実用流用は禁止）
  - **本番稼働判定**: **未実施（対象外）**（`ISOLATED="yes"` 限定、`online/deploy.mjs` は `manifest.schema !== 1` を拒否のまま維持、`main` 未マージ）
- **作業ブランチ**: `job/v4-phase2-antigravity`
- **確定監査起点ブランチ / SHA**: `job/v4-phase1-audit` / `3bf3932c76b845ae864157b9d376f7e14f4bff92`
  - **工程1最終試験対象コード SHA**: `7f562747bb3c5317f2d47934abed4924d97a1c96`（`7f56274..3bf3932` は `AGENTS.md`, `docs/design/v4-phase1-independent-audit.md`, `docs/design/v4-phase1-progress.md` の文書差分のみであることを検証済）
  - **祖先検証**: `10c636d` (`job/source-catalog`) → `c4e9ec2` (`job/v4-phase1`) → `db4410e` (`job/v4-phase1-antigravity`) → `7f56274` → `3bf3932` (`job/v4-phase1-audit`) の全祖先関係を `git merge-base --is-ancestor` で確認済。`origin/main` は `9658c2a219265dd10b52f12072428373c888e24a` で不変。
- **仕様正本**:
  - [v4 正式要件・工程仕様](v4-requirements.md)
  - [工程1 独立監査報告](v4-phase1-independent-audit.md)
  - [工程1 進捗台帳](v4-phase1-progress.md)
  - [v3.1 補足仕様](2026-12-11-v3.1-supplement.md)
  - [正式仕様書 v3.0 研究監査補足版](../../電験三種_模試自動生成_Codex実装原本_v3.0_研究監査補足版.txt)（SHA-256 `5ad4dbf6125e7dc371cfce9475fa47ccfc804c9dbee286f91091c9a56097719b` 一致確認済）

---

## 1. 実行環境と監査環境との比較・健全性確認

| 項目 | 工程1独立監査環境（Codex） | 本工程2実装環境（Antigravity VM） | 差異の影響と対処 |
|---|---|---|---|
| OS / Arch | Debian 13 `x86_64` | Ubuntu 24.04 `x86_64` (glibc 2.39) | 問題なし |
| Python / SQLite | Python 3.12.14 / SQLite 3.53.1 | Python 3.12.16 / SQLite 3.45.1 (FTS5 trigram) | `requirements.lock` + `requirements-r2.lock` ハッシュ検証済、`pip check` 正常 |
| Node / npm | Node 24.22.3 / npm 11.19.1 | Node v22.23.5 / npm 12.2.2 | WebCrypto Ed25519・`node:test` 互換確認済。Miniflare 実行は `node -e` を避けファイル実行を維持 |
| Workers 隔離基盤 | Miniflare 4.20260730.0 / workerd 1.20260730.1 | Miniflare 4.20260730.0 / workerd 1.20260730.1 | `online/package-lock.json` で同一版固定 |
| Browser / Font | Playwright 1.65.3 / Chromium 156.0.8078.79 / `OpenAI Sans` | Playwright 1.65.3 / Chromium 159.0.8154.6 / `DejaVu Sans` | 旧 `~/.config/fontconfig/conf.d/99-denken3-sans.conf` を削除し `fc-cache -f` で OS 既定 `DejaVu Sans` に復帰。`7f56274` の `denken3/circuits.py` SVG viewBox 左右余白修正によりユーザー fontconfig 変更なしで合格することを確認 |
| 非公開原典DB / R2 | 非接続（隔離検証） | `.catalog-data` 不在、R2/CF 環境変数なし | 実原典・実承認・実R2は未接続のため**実教材供給は HOLD**、隔離合成およびローカル検証済みレシピで機能検証を実施 |

---

## 2. 既存候補・エンジン・承認状態の棚卸し（P2-A / P2-E）

1. **理論オリジナル作問器・検算器（ローカル利用可能）**:
   - `denken3/theory/generate.py`（`NUMERIC`, `CONCEPTS`, `knowledge_formats.FORMATS`, `compose.RECIPES`, `KNOWLEDGE_B`）および `denken3/paper_two_theory.py`（`EXTRAS` 2種＋追加回路図3種）により、理論全9分野（静電気 `electrostatics`、電磁気 `electromagnetism`、直流回路 `dc`、単相交流 `ac`、三相交流 `three-phase`、過渡現象 `transient`、電気計測 `measurement`、電子理論 `semiconductor`、電子回路 `electronics`）を網羅。電子回路 B 問題（`opamp-inverting`, `summing-amplifier-limit`, `logic-gate-b`）および連動2小問 B 問題を含む。
   - 検算器 `denken3/verify.py`（`CHECKER_VERSION = "3"`）: SymPy/Pint 別立式・MNA 回路検算、Z3 強Kleene論理検算、A1 表示丸め・最近傍誤差区間一意性、SVG 許可要素検証、4部品ハッシュ（`problem_core`, `figure`, `explanation`, `scoring_rule`）を実装済。
   - 類似・需要評価: `denken3/theory/similarity.py`（`exact` / `variant` / `review` / `distinct`）、`denken3/theory/skills.py`（要求技能 `skills`、段階数 `stages`、難度帯 `foundation` / `standard` / `extended`、B両経路の正答位置偏り検査 `answer_position_warnings` / `predictable_positions`、実質同一操作重複検査 `repeated_operations`）。
2. **固定オリジナル候補キャンペーンの状態**:
   - 第1回候補 `RULES_V4` (`theory-r7-upper-r4`, `ACTIVE_REVISION = 4`) および第2回候補 `theory-practice-02` (`denken3/paper_two.py`) の各18大問・22解答欄が存在。
   - **重要制約**: `7f56274` での `denken3/circuits.py` viewBox 修正により図・検証器ハッシュが更新されているため、過去の私有チェックポイント上の旧レビュー受領記録を自動流用することはできない。また本リポジトリ内に独立監査者の実承認署名鍵および実公開権利証跡は存在しない。したがって**実承認済み固定オリジナル模試の公開可能回数は 0 回（HOLD）**とし、工程2ではローカル検算・正答位置点検・監査待ちパック出力および隔離テスト鍵での Schema 2 署名検証を実施する。
3. **旧非公開回帰資産・原典目標との分離**:
   - 旧個人練習 81大問・107解答欄（`denken3/personal_practice.py`, `practice_assembly.py`）は非公開回帰資産として維持し、Schema 2 本番候補へ混入させない。
   - 収録目標は理論31年・電力31年・法規15年（77科目年）。本環境に実原典 SQLite（`three-subjects-complete-2026-12-10`）はマウントされていないため、過去時点の件数を現在値として転用せず、実原典接続は**未測定・HOLD**と明記して A/B/C の隔離契約検証と C 代表変種検算を実施する。

---

## 3. 工程2 実装設計と検証契約

### 3.1 Schema 2 署名付きプール編成契約（`pools` v1 — P2-B, P2-C, P2-03, P2-04, P2-06, P2-09）
- **署名範囲と後方互換**:
  - `catalog.drills` は引き続き `{}` 固定（署名外 `drills` による配信を禁止）。
  - 任意のトップレベル配列 `catalog.pools`（および世代保持用 `catalog.retainedPools` が不要な設計として各 `pool` の `id` / `contractVersion: 1` と許容 `keys` を `pools` に含めるか、`retainedPools` も署名対象に含める）を導入し、存在する場合は `releaseStatement(catalog)` の正規化署名対象に必ず含める。Phase 1 形式（`pools` なし）の署名検証バイト列は完全に不変。
  - Worker はその場で承認や署名を発行せず、署名済み `pool` に列挙された `keys` のうち現在も `allowed(member, key, auth)` と R2 ハッシュ・4部品ハッシュを満たす候補だけから決定論的に選択する。クライアント入力から候補リスト・配点・制限時間・制約を上書きすることはできない。
- **プール種別**:
  1. **`variable_mock`（可変フル模試: Mode `D` / 横断原典 Mode `B`）**:
     - 硬い条件（絶対条件・緩和不可）: `SessionProfile` 公式枠順・A/B区分・小問配点・制限時間・選択B群、全候補の現行 `rights` & `specialist` 4部品承認、同一問題ID禁止、同一 `family` 禁止、同一 `source` 禁止（Mode B）、`catalog.enemies` 同時出題禁止、枠または全体の分野下限/上限（`slotTopics` / `topicBounds`）、難度・段階数上限（`levelBounds` / `maxTotalStages`）、必須要求技能（`requiredSkills`）。
     - 選好（明示された優先順位のみ、不適格教材での穴埋め禁止）: `policy: "unseen"` 時は当該所有者の既見（`member` / `source` / `family` が既見、または未知 `null` を完全初見扱いしない優先順: 完全初見 > 原典位置未知 > 既見）で整列。`policy: "unseen_strict"` または候補不足時は `supply_insufficient` を返し、組合せ不能 `constraint_unsatisfiable`・探索上限到達 `search_exhausted`・承認保留 `hold` を `generation_jobs` と応答で明確に区別する。同一 `(catalog, poolId, owner exposure state, seed, policy)` から同一計画が再現される。
     - **Mode B の由来検証**: `origin.kind === "source"` かつ `origin.sitting` が同一科目の有効試験回（例 `theory:2023:first`）、`origin.position` が元試験回の同一区分枠（`^A[1-9]\d*$` / `^B[1-9]\d*$`）であることを検証し、A の「同一試験回・同一番号固定」を誤流用しない。署名付き Mode B は独立原典照合接続まで `HOLD`（隔離合成 `synthetic-match` のみ許容）。
  2. **`topic_drill`（分野別部分演習: Mode `E`）**:
     - 指定項目: `subject`（工程2は `theory`）、`topic`（主分野または `"all"`）、`size`（希望大問数 `1..8`）、`policy`（`"unseen"` 初見優先 / `"random"` 既見込み）、任意の再現用 `seed`。
     - 部分演習契約: B 問題の共通文と `(a)(b)` 小問は常に一体で出題・採点し、選択B除外（`optional`）を設けない。満点は選択された全小問の配点合計、制限時間は `max(minSeconds, secondsPerQuestion * count)` とし、100点90分フル模試に偽装しない。`unseen` は既見（`member`/`family`/`source`）で穴埋めせず、`0` 問なら `stage: "insufficient"`、希望未満なら実大問数・実解答欄数・不足大問数（`shortage`）を明示する。

### 3.2 成績分析初版 算式・分母・期間・弱点基準（P2-D, P2-07, P2-10）
- **API**: `GET /api/analysis?subject=theory&mode=all&days=all&sitting=&topic=&secondary=`（所有者分離、D1 `attempts_owner_graded` 部分索引を用いた上限付き取得、問題文・正答・解説・内部監査詳細は一切非含有）。
- **追加マイグレーション**: `online/migrations/0003_phase2_analysis.sql`（既適用 `0002_plans.sql` は無改変。`0001 -> 0002 -> 0003` と `0001+0002 -> 0003` の両経路を検証）。
- **集計定義**:
  - **対象**: 当該 `owner` の採点確定済み受験（`result IS NOT NULL`）。現行 `CATALOG` で教材が失効しても `snapshot` / `result` から過去得点を保持する。
  - **期間境界**: `days` が数値 $D \in \{30, 90\}$ のとき、基準時刻 `now`（秒）に対し `cutoff = now - D * 86400`、完了時刻 `finished = snapshot.finished ?? started` が `finished >= cutoff` の受験を対象とする（閉区間境界）。
  - **小問区分と分母**:
    - 採点対象欄（`activeGraded`）: `status` が `"correct"`, `"wrong"`, `"unanswered"` の小問。`maxPoints = Σ points`, `earnedPoints = Σ earned`, `lostPoints = maxPoints - earnedPoints`（未回答は採点対象のため `lostPoints` に含め `unansweredParts` に計上）。
    - 選択除外欄（`"excluded"`）: 別の選択Bを選んだため採点対象外の欄。すべての正答率・満点・失点分母から除外し `excludedParts` に別計上。
    - 選択未確定欄（`"unselected"`）: 締切時に選択B未確定だった候補群。受験全体の満点は `snapshot.maximum`（例: 理論100点 = 必須90点 + 未選択枠10点、`unselectedSlots = snapshot.unselected`）を維持し、主分野別集計では選ばれなかった両候補への二重失点計上（20点計上）を防ぐため主分野の `gradedParts` 分母には混ぜず `unselectedCandidateParts` として別表示する。
  - **主分野と副分野**: 各採点対象欄は `part.topic`（主分野）に **1回だけ** 計上し、全主分野の `gradedParts` / `earnedPoints` / `maxPoints` / `lostPoints` 合計が全体集計と厳密一致する。`secondary` クエリ指定時は該当副分野を持つ小問への絞り込みのみに用いる。
  - **初見 / 再受験 / 未知**: `part.first === true` → `firstSeen`、`part.first === false` → `repeat`、`part.first === null`（および `snapshot IS NULL` の旧履歴）→ `unknown`。未知を初見に合算しない。
  - **公式基準点（60%目安）比較**: フル模試モード（`A`, `B`, `C`, `D`）かつ `sitting` と `ruleRevision` が記録された受験のみ `referencePoints = ceil(maximum * 0.6)` と比較し、Mode E 部分演習および旧履歴は比較対象外（`benchmarkEligible: false`）とする。
  - **学習時間**: `elapsedSeconds = Σ snapshot.elapsed`（試験経過時間）と `activitySeconds: null`（学習活動時間：初版未計測）を分離表示する。
  - **弱点候補初期案**: 対象科目の直近 **90日**（`finished >= now - 90 * 86400`）において、主分野ごとに **`gradedParts >= 10` かつ `attempts >= 2`** を満たす場合のみ判定対象とする（未満は `state: "insufficient_data"` として断定しない）。判定対象のうち `pointRatePermille = round(earnedPoints * 1000 / maxPoints) < 600`（得点率60%未満）または（`pointRatePermille < 750` かつ `lostPoints >= 15`）を弱点候補とし、`lossRatePermille = 1000 - pointRatePermille` 降順 → `lostPoints` 降順 → `topic` 昇順で並べ、分野別演習 E（`/practice`）への直接導線を返す。

### 3.3 C 代表回・代表変種検証（P2-E, P2-05）
- 対象試験回（例: `theory:2025:first` 18枠）に対し、枠対応の改変候補（元問題識別子・`sourceVersion`・`recipeVersion`・改変手法・条件変更）を `verify()`（別立式/MNA/Z3・表示丸め・図・全肢・解説・正答）で独立検算し、無改変穴埋めや別枠流用を拒否する。
- **代表個別変種の成立枠数**と**試験回全18枠の完全成立**を別指標で出力し、未成立枠を可視化する。1枠でも未成立または独立原典照合・実専門承認が欠ける場合は実配信 `HOLD` とする。

### 3.4 Android 向け 5 画面 UI/UX（P2-F, P2-08, P2-11）
- `/`, `/mock`, `/practice`, `/analysis`, `/history` の5画面ルーティングと下部ナビ（受験中・結果・復習中は非表示）を接続。既存の `/` からの開始・中断再開・復旧コード・空バンク表示およびオフライン単一HTML回帰をすべて維持する。

---

## 4. Checkpoint 1 当時の受入状況（履歴）

| ID | 項目 | 現在の状態 |
|---|---|---|
| P2-01 | 基準保全（`3bf3932` 祖先・文書差分確認・専用枝・C01〜C12維持） | **起点検証済**（最終回帰で再確認予定） |
| P2-02 | 固定D（プロファイル・B両経路偏り点検・計画〜復習・実承認HOLD分離） | 実装予定（Step 2） |
| P2-03 | 可変D（署名付きプール・複数seed・同seed再現・制約/選好・不足/不成立/打切り区別） | 実装予定（Step 2–3） |
| P2-04 | A/B（公式回完全性・横断原典Bの元回/元枠保持・欠損/未照合拒否・実経路HOLD） | 実装予定（Step 2–3） |
| P2-05 | C代表検証（元版/レシピ版・条件変更・数式/図/全肢/解説検算・未成立枠可視化） | 実装予定（Step 5） |
| P2-06 | 分野別演習E（主分野・大問数・初見優先/ランダム・共通文保持・不足表示・別集計） | 実装予定（Step 2–3） |
| P2-07 | 成績分析初版（手計算一致・主分野非重複・副分野絞込・初見/既見/未知・90日弱点基準） | 実装予定（Step 4） |
| P2-08 | 学習導線（5画面接続・分析からEへの導線・F未実装明示・再開/復旧） | 実装予定（Step 5） |
| P2-09 | 拒否・原子性（計画後失効・R2破損・版不一致・署名改ざん・並行/再送・得点保持） | 実装予定（Step 2–4） |
| P2-10 | DB互換（`0001 -> 0002 -> 0003` / `0002 -> 0003`・トリガー/索引/旧履歴保全） | 実装予定（Step 4） |
| P2-11 | UI（320/390/412px・選択B両経路・固定/可変/E/分析・オフライン・Android実機チェックリスト） | 実装予定（Step 5） |
| P2-12 | 最終全回帰（旧421件相当＋工程2追加全件、直接ファイルログ・終了コード・SHA記録） | 未実施（Step 6） |
| P2-13 | 隔離境界（通信禁止 `deploy.mjs` 拒否到達・`ISOLATED="yes"`・空バンク・旧資産非公開） | 既存維持＋追加確認予定（Step 6） |
| P2-14 | 引継ぎ・独立監査指示（最終台帳・リモート一致・後任Codex監査手順） | 未実施（Step 6） |

---

## 5. 再開コマンド（Checkpoint 1 時点）

```bash
git checkout job/v4-phase2-antigravity
npm test --prefix online
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a
```

---

## 6. 【WIP・中断引き継ぎ】Checkpoint 2（工程2は未完成）

状態: **WIP / 中断（未完成）**。以下の未試験コードを破棄せず保存した。合格を主張しない。

### 6.1 実装済み（検証済）
- 基準保全の検証のみ（台帳、`AGENTS.md` リンク）。fe12fc0 時点で `npm test --prefix online` 16 pass / 0 fail、`pytest tests/test_browser.py -k orthogonal` 2 passed。

### 6.2 実装途中（WIP・未試験）
- 新規 `online/assembly.mjs`: 可変D/B・分野別E のプール検証、`describePools`、新規性階層、有界探索 `assemblePoolPlan`（`supply_insufficient` / `constraint_unsatisfiable` / `search_exhausted` / `approval_insufficient` 区別）、独立読戻し `verifyVariableSelection`。
- `online/contracts.mjs`: 署名文に任意 `pools`、provenance モード B/E、`permitted()` の assembly 計画対応。
- `online/plans.mjs`: `createPlan` の旧経路/プール経路二重化、プール不足等を `generation_jobs` に記録。
- `online/worker.mjs`: `describePools` の import のみ（未使用）。
- `denken3/schema2_release.py`: `pools` 署名、`build_member` 拡張、`pool_member_rules`、`build_signed_pool_catalog`。

### 6.3 未着手
`0003_phase2_analysis.sql`、`/api/analysis`、分析UI、5画面ルーティング（`/mock /practice /analysis /history`）、C代表検証、追加テスト一式（プール・分析・移行0003・UI 320/390/412px）、Android実機チェックリスト、独立監査指示書、最終全回帰。

### 6.4 テスト結果
WIP 変更後のテストは**一切未実行**。Python 全件 pytest は工程2で未実行。

### 6.5 既知の欠陥・未検証
- `assembly.mjs` が `online/test-runtime.mjs` のモジュール一覧と `online/deploy.mjs` のファイル一覧に未追加 → 現状 `npm test --prefix online` は失敗する可能性が高い。
- `describePools` 未使用、`/api/courses` に `variableMocks`/`topicDrills` 未出力。
- `plans.mjs` のレート制限 `INSERT OR IGNORE ... WHERE count<48` 未試験。
- 実教材供給は権利・独立承認不足で HOLD。実機Android・実R2/DB は未確認。

### 6.6 再開手順
1. `git checkout job/v4-phase2-antigravity`
2. `assembly.mjs` を `test-runtime.mjs` と `deploy.mjs` に追加、`/api/courses` に `describePools` を接続
3. `npm test --prefix online` で緑化 → プール試験（複数seed再現・不足/不成立/打切り区別・署名改ざん・Python↔Node 一致）
4. Mode E、0003移行＋分析、C代表検証、5画面UI＋Playwright、全回帰、最終台帳・監査指示書

P2-03/04/06/09 = WIP（未試験）。他は 4 章の通り。

## 7. Dots継承記録（中間・工程2未完）

- 専用枝: job/v4-phase2-dots。停止・保存済みCarbonの先端 7210290a3e13e9090256f92658cdf4c3ae99e720 を使用。監査起点 3bf3932c76b845ae864157b9d376f7e14f4bff92 から +2 / -0（merge-base一致）。開始時のmainは 9658c2a219265dd10b52f12072428373c888e24a。不変更。
- GitHubの指定スナップショット全301 blobをローカルで git hash-object により照合。利用環境はDot固有クラウド Debian 13 / Python 3.12.16 / Node 24.24.0 / SQLite 3.53.1 / Miniflare 4.20260730.0 / Chromium 131.0.6778.0。固定lockで依存を準備。本番資産なし。Work/Codex別タスク、外部AI API、main操作・配備なし。
- Workersの組込みモジュール欠落の修正後、既存 Node 16件合格。旧ブラウザのフォント/図 2件合格。続いて可変D、横断B、E、供給/承認/制約/打切り、失効/破損、署名境界のNode追加5件が合格。権利を部品と対象版に束縛するPython→Workerd署名付きD/E統合 1件合格。全件最終試験の代替ではない。
- 現時点での実教材供給はHOLD。本番は未実施。C最大18枠の全部成立や実Android、本番D1/R2、独立承認済み教材をこの段階で主張しない。
- 署名付きpoolsは署名外編集の経路にしない。初見優先は完全初見の解が見つからない場合だけ未知、その後既見に広げる。探索上限を制約不成立と混同しない。E不足時に既見を補填しない。対象外サイトや外部への接続を伴わないテスト。
- 分析・追加0003のWorkers重点7件が合格（手計算、旧履歴、索引、期間境界、承認失効後の成績、匿名所有者分離）。DBの旧マイグレーションには変更なし。
- C代表の隔離合成7/18枠を独立検算、未成立11枠。固定Dは監査待ち候補1回の両B経路の構造・偏り点検を実行。押印・公開は0回。専用Python試験16件が合格。後続監査・実機手順は v4-phase2-independent-audit-handoff.md。

## 8. Dots最終実装・隔離受入台帳

隔離回帰は下記結果。次は別担当の独立監査のみを推奨し、実教材供給や本番の解禁・工程3開始を認めない。

| 項目 | 隔離結果・根拠 | 残る制約 |
|---|---|---|
| P2-01 | 監査祖先、起点SHA、301ファイル、既存施策/lockと0001/0002不変、専用枝に分離 | 工程1の再実装なし |
| P2-02 | 合成固定Dで計画、任意開始、保存・再開、両選択B経路、提出、履歴・復習。ローカル監査待ち固定候補1回／18大問・22欄、経路ごと100点20採点欄、偏り警告0 | 独立専門承認・公開権利は未取得。候補の新規性/解説品質の独立判定は別 |
| P2-03 | 可変Dのseed123/932、同seed再現、選択制約、候補不足/承認保留/制約不成立/探索打切り、Python↔JS署名文と改ざん拒否 | 承認済み実バンクなし・負荷は未測定 |
| P2-04 | Aの同一回完全枠/Bの異回横断・元位置の隔離検査。試験センター公表R7上理論の配点表22欄、枠・時間を隔離規則と照合 | 公式の回構成の突合であり実原典データとの結合ではない |
| P2-05 | Cで代表1候補回の合成変種7/18枠を検算。改変の元版・レシピ・条件・別立式、配点、図、肢、解説、版の検査。全枠成立0・未成立11 | 実原典未接続、実回未成立。サイトでの実C配信なし |
| P2-06 | Eで、希望大問・分野・初見/ランダム、不足表示・別満点、B共通文と全小問の一体採点、履歴・保存を検証 | 実演習問題の供給は承認待ち |
| P2-07 | 7件、手計算の15得点/33採点分母/18失点、全体満点38、6欄・除外2/未確定候補2、期間、旧履歴、初見/既見/未知、90日条件、上限 | 活動時間は未計測。最新250件の上限により弱点の完全性を保証できない場合は出さない |
| P2-08 | 5画面・結果→分析・弱点→E、開始済みの中断と復旧。未実装F・横断誤答・新規生成は提供しない表示 | 未開始のready計画をタブ閉鎖後に改めて表示するUIは未実装。受付の本格永続UXは後続要件 |
| P2-09 | 失効、破損、署名・鍵・権利、版、別所有者、並行開始/提出・同じリクエストの再送、失効後得点維持/復習不可 | 合成・隔離検証のみ |
| P2-10 | 新規0001→0002→0003、既存0002→0003、旧得点・復旧・露出・制約／部分索引を確認 | 実D1移行・復元は対象外 |
| P2-11 | 320/390/412px Playwright、選択17/18、固定D/可変D/E、分析・履歴、サーバ書込後の応答消失と再送、再読込、既存オフライン回帰を検証 | Android実機は未実施。Androidチェックリストを同梱 |
| P2-12 | 最終テスト下記（構成・環境・ログ） | 合格数で実教材品質を代用しない |
| P2-13 | local Workerdで非隔離Schema 2拒否、配備禁止分岐に通信前到達、空バンク、既存の匿名運用・旧資産非公開を確認 | 実本番に未接続。試験用のlocalhostだけ使用 |
| P2-14 | 進捗台帳・後続独立監査指示・実機手順・コードと追加テストを同じ枝に保存 | GitHubの実refが完全コミットIDの正本 |

### 最終テスト実測

- `npm test --prefix online`：28合格、失敗・skip・cancelled・todoすべて0、終了0。18394.970611ms、完了 2026-12-13T09:45:04.643403+00:00 UTC。直接ログ SHA-256: e84cb3051e84aba9d18b8a3793609f3d0d924b9dca72396cc07fa32cbe5fc2d1。
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a`（PATHに隔離用Chromium 131を指定）：425 passed in 173.48s (0:02:53)、失敗/skip/xfail報告なし・終了0、完了 2026-12-13T09:51:56.571572+00:00 UTC。直接ログ SHA-256: 8be0ce579686a4e67e7b684200b6e4240704b15bac719be241603655812ff71d。
- 最初のPython全件走行は424合格/1失敗。Chromium 131のisPointInStrokeがDOMPoint引数を受け取れず、SVGPointで**同一座標・同一ポリライン判定**を使用する互換修正。チェック削除・許容位置変更・skipなし。新しいブラウザの取得は403だったため、互換修正後に単独1試験とPython全件を再実行。
- 実行コードと元ファイルのmanifest 311対象（台帳を除く）を局所blob検算で保存対象と照合。旧仕様・既存lock・旧DB移行は差分なし。上記のNode試験後の変更はPython側のテスト互換と文書のみで、Nodeの対象ファイルは変更なし。ブラウザE2Eの通信はローカル隔離Workerへ転送。新しい本番読取・配備操作なし。
- 公式配点根拠：[R7上理論・公開配点表](https://www.shiken.or.jp/chief/upload/20250831_ch_third_a01.pdf)、[公式CBT案内](https://www.shiken.or.jp/shiken/cbt/)。旧結果で上書きせず、実Android・実原典・公開権利・独立承認はそれぞれ未確認。


モデル・経路：Dot本体の特定モデル名／推論強度は未確認。分析・C/固定D検証・モバイルUIの3分担当には、Dotのネイティブサブエージェントとして実際に GPT-6.3 Astra / xHigh を指定。根幹統合と試験・GitHub記録はDot本体。別Work / Codexタスクは起動せず、追加課金や契約変更はしない。GitはGitHub接続のオブジェクトとfast-forward ref更新を使用（CLIへの認証設定変更なし）。実環境への公開操作、本番デプロイ、mainマージ、工程3開始なし。


## 9. 独立監査完了（2026-12-13 UTC）

P2-01〜14および工程1のC01〜12の隔離受入を確認。最終コードは上記SHA。監査報告と本台帳を含む専用枝のHEADを再開時に照合する。3件の再現・修正、D/Bの全組合せ照合、分析の手計算、別フォント試験を追加。C合成7/18枠・完全回0。実確認事項と再開条件は [工程2 独立品質監査](v4-phase2-independent-audit.md) を参照。第8章までの試験数と状態は前任の実施時点の記録。
