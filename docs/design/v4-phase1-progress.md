# 電験三種総合学習システム v4 工程1 進捗台帳

**最新判定　PASS（隔離工程1正式完了、工程2移行可）**　[独立監査と次回指示](v4-phase1-independent-audit.md)。以下の第9節までは時点別の履歴。

- **Antigravity引き渡し時の状態**: **完了（隔離受入試験・全回帰合格、独立監査待ち）**。工程2は未着手・本番未デプロイ・main未マージ。
- **作業ブランチ**: `job/v4-phase1-antigravity`
- **起点ブランチ**: `job/source-catalog` (`10c636d99f103b279ff3ae2952194391ce7fbeb2`)
- **引き継ぎ基準 SHA（前任 Codex `job/v4-phase1` HEAD）**: `c4e9ec2f547aa9c1bd0bcf11260bf1dc507b78b2`
- **チェックポイント SHA**: `cee9037`（環境・仕様）→ `a36b05b`（D1移行・契約）→ `cb011ba`（署名・Registry接続、全回帰の対象コード）
- **仕様正本**: [v4 正式要件・工程仕様](v4-requirements.md)

---

## 1. 前任 Codex からの引き継ぎと中断地点

前任 Codex セッションは `job/v4-phase1` に以下の 3 コミットを push した後、「旧 DB からの移行と、既存の独立署名を使った承認確認を検証します。」の途中で使用量上限により強制中断された。

- `d07d461830`: `denken3/session_ledger.py`, `online/theory-shape.json`, `tests/test_session_ledger.py` — `SessionProfile` と原典カタログの接続台帳。
- `6b886c5474`: `online/contracts.mjs`, `online/contracts.test.mjs`, `online/phase1-fixture.mjs`, `online/synthetic.mjs` — Schema 2 契約、4 部品ハッシュ、合成ゲート・由来・配点・選択 B・法令基準日ゲート。
- `c4e9ec2f54`: `online/migrations/0002_plans.sql`, `online/plans.mjs`, `online/plans.test.mjs`, `online/worker.mjs`, `online/test-runtime.mjs`, `online/mobile-fixture.mjs`, `online/deploy.mjs`, `templates/personal-practice.js`, `tests/test_online_cbt.py` — 所有者付き計画、D1 露出・閲覧・採点スナップショット、CBT 接続。

---

## 2. 実行環境と環境固有差異への対処根拠

- **OS / ハードウェア**: Ubuntu 24.04 (`linux x86_64`, glibc 2.39), 2 vCPU, RAM 7.8 GiB
- **Python**: 3.12.16（`.venv` へ `requirements.lock` 26件＋`requirements-r2.lock` 7件を `--require-hashes --only-binary=:all:` で導入、`pip check` 合格）
- **SQLite**: 3.45.1（FTS5 `trigram` 動作確認済）
- **Node.js / npm**: v22.23.5 / 12.2.2（`online/node_modules` へ `npm ci --prefix online` で `miniflare@4.20260730.0`, `@cloudflare/workerd-linux-64@1.20260730.1` 含む 26 パッケージ導入）
- **Playwright / Chromium**: `playwright==1.65.3` + Chromium `159.0.8154.6`
  - **対処根拠 1（`chromium` コマンド不在）**: 本環境は `PATH` 上に `chromium` コマンドがないため、`setup-phase0.sh` を `command -v chromium` が真の場合のみ従来チェックを行い、不在時は `.venv` 内 Playwright 同梱 Chromium の起動を確認する形へ最小修正した（旧 Codex Cloud 互換を維持）。
  - **対処根拠 2（`requirements-r2.lock` 導入）**: 初期 `pytest` で `tests/test_catalog_backup.py` の 5 件が `botocore` 不在で skip となったため、`docs/catalog/r2-backup.md` 手順と同一の `requirements-r2.lock`（ハッシュ検証付きホイール）を `setup-phase0.sh` に追加して skip を解消した。
  - **対処根拠 3（SVG `sans` フォント解決差異）**: Ubuntu 24.04 既定の fontconfig では Schemdraw SVG の `font-family="sans"` が字幅の広い `DejaVu Sans` に解決され、`tests/test_browser.py::test_orthogonal_labels_and_b_numbering_in_html`（320/412px）が `rect["x"] >= limits["x"] - 1` で失敗した。`denken3/circuits.py`（`check_artifact` ハッシュ対象）およびテストコードは一切変更・緩和せず、ユーザー環境 `~/.config/fontconfig/conf.d/99-denken3-sans.conf`（Git 管理外、`setup-phase0.sh` で `fc-match sans` が `DejaVu` を返す場合のみ設定）にて `sans-serif` に `Liberation Sans` / `Noto Sans CJK JP` を優先割当して解決した。
  - **補足（Miniflare D1 `PRAGMA` 制約）**: `workerd`/D1 の authorizer は `PRAGMA integrity_check` を `SQLITE_AUTH` で拒否する一方、`PRAGMA quick_check`・`PRAGMA foreign_key_check`・`PRAGMA table_info` を許可することを実測確認したため、`online/test-runtime.mjs` の段階移行検査では `PRAGMA quick_check` と `PRAGMA foreign_key_check` および `online/deploy.mjs` 同一の4テーブル結合検証を用いる。

---

## 3. テスト実測ログ（Checkpoint 2 時点）

| 実行対象・時期 | コマンド | 実測結果 | 対象コード版 |
|---|---|---|---|
| Workers 統合ベースライン | `npm test --prefix online` | **8 passed, 0 failed, 0 skipped** (22.9s) | `c4e9ec2f54` |
| Python 初期ベースライン（R2・fontconfig前） | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a` | 390 passed, **2 failed**, **5 skipped** (190.87s) | `c4e9ec2f54` + `setup-phase0.sh` 仮修正 |
| R2・fontconfig 対処後 | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/test_browser.py tests/test_catalog_backup.py -q -r a` | **38 passed, 0 failed, 0 skipped** (26.28s) | Checkpoint 1 (`cee9037`) |
| Step 2 Workers 統合・移行・契約・ガード | `npm test --prefix online` | **11 passed, 0 failed, 0 skipped** (24.02s) | Checkpoint 2 作業ツリー |
| Step 2 試験回台帳（3科目） | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/test_session_ledger.py -q -r a` | **3 passed, 0 failed, 0 skipped** (2.99s) | Checkpoint 2 作業ツリー |

---

## 4. 付録B 受入条件の対応状況（Checkpoint 2 当時の履歴、現行判定には不使用）

| 項目 | 状態 | 根拠・残作業 |
|---|---|---|
| 1. 試験回台帳・公式規則 | **実装・検証済（合成/メモリDB）** | `tests/test_session_ledger.py`（理論・電力・法規、競合候補 `unverified`、枠外 `unmatched`、欠損年 `missing`）および `online/contracts.test.mjs`（電力/法規プロファイル契約・`provisional`/基準日欠落/配点不一致/必須枠不足拒否）合格。実原典 DB の公式照合は未実施。 |
| 2. 由来・公開判定・独立署名 | **実装・検証済（隔離）** | `online/contracts.mjs` は合成（`synthetic-ready` / `synthetic-pass`）まで。既存の `Registry`・`verify()` 4部品ハッシュ・`audit_key`・`DENKEN3_RELEASE_TRUST` Ed25519 分離署名・失効伝播と Schema 2 の接続を Step 3 で実装・検証予定。 |
| 3. 受験計画・再承認・固定化 | 実装済・**署名時再検証残** | `online/plans.mjs` / `online/worker.mjs` 実装済。Step 3 で署名付きカタログへの計画作成後失効・署名偽造拒否を接続予定。 |
| 4. 露出・閲覧・採点スナップショット | **実装・移行連携検証済** | `online/migration.test.mjs` で旧 `exposures` から `question_exposures`（`prior_member`/`prior_family`）への引継および旧履歴 `snapshot=NULL` 維持を実測確認。 |
| 5. 非同期生成との接続契約 | 実装済（D1台帳契約） | `generation_jobs` スキーマ・`stage`/`kind`/`reason`/`retry_of`/`plan_id` 定義済。 |
| 6. D1 移行・既存資産維持・復旧 | **実装・検証済（隔離D1）** | `online/worker.mjs` `/api/recover` を `plans` 所有者にも対応（`0001` 互換維持）。`online/migration.test.mjs` で `0001 -> 0002` 非破壊移行・旧得点保持・中断再開・再送/並行不変・`quick_check` / `foreign_key_check` 合格を確認。本番 D1 実移行・実巻き戻しは対象外・未実施。 |
| 本番隔離ガード（`ISOLATED="yes"` / `deploy.mjs`） | **実装・明示検証済** | `online/contracts.test.mjs` で `isolated: "no"` 時 Schema 2 が `503` 拒否されること、`online/deploy.mjs` が前提変数欠落で即時終了し `manifest.schema !== 1` 拒否を保持することを確認。 |
| 最終全件回帰・ブラウザ縦断 | **完了** | 下記「最終全回帰」参照。 |

---

## 5. Antigravity 最終全回帰（対象コード `cb011baad8aae38e35551c93f366da31ff0f1505`）

| コマンド | 実測 |
|---|---|
| `npm test --prefix online` | **13 passed, 0 failed, 0 skipped, 0 cancelled**（30s） |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a` | **400 passed, 0 failed, 0 skipped**（201.21s） |
| `pytest tests/test_schema2_release.py` | 2 passed（Python↔Node 正準バイト一致、`Registry`→Ed25519署名→Miniflare(workerd+D1+R2) で B17/B18 とも 100/100、署名改ざん・信頼鍵欠落/不一致・権利未確認・法令基準日欠落・失効後の開始拒否と履歴保持） |

## 6. 停滞の観測条件と回避策（内部原因は未確定）

`node --input-type=module -e "<script>"` から起動した Miniflare は `ready` 後の `getD1Database()` 等のプロキシ接続で応答せず、`SIGTERM` でも終了しなかった（`workerd` は defunct 化）。ファイルとして実行した `node --test` 側は正常。`tests/test_schema2_release.py` の `_run_node` を一時 `.mjs` ファイル実行に変更して解消した（タイムアウト延長・skip・テスト削除は不使用）。

## 7. 範囲境界・未確認事項

- 工程1で再利用した承認範囲: `Registry` 状態/依存失効、`verify()` 4部品ハッシュ、`audit_key`、`DENKEN3_RELEASE_TRUST`↔`env.RELEASE_TRUST` Ed25519、`rights` と `specialist` の4部品別管理。
- 工程2以降: 非同期生成基盤の実運用、Schema 2 の本番有効化（`deploy.mjs` は `manifest.schema !== 1` を拒否のまま）。
- 未確認: 実原典 SQLite / 非公開 R2 での被覆実走、Android 実機、本番 D1 の実移行・Time Travel 復旧。

## 8. Antigravity引き渡し当時の再開コマンド

```bash
git checkout job/v4-phase1-antigravity && bash setup-phase0.sh && npm ci --prefix online
npm test --prefix online
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a
```
注意: Miniflare を使う Node スクリプトは `node -e` ではなくファイルとして実行すること。

## 9. 独立監査開始（job/v4-phase1-audit）

db4410e を別作業ツリーへ継承。上の第4節はCheckpoint 2当時の履歴。未判定。権利証跡欠落と正準化差の再現結果は[独立監査](v4-phase1-independent-audit.md)参照。

### 署名・台帳の中間検証

4171d1d から schema2_release、session_ledger、contracts、worker、deploy と試験を修正。テスト鍵による権利欠落再現を受け、部品別対象を必須化し承認イベントを再検証。外部通信禁止で deploy の Schema 2 拒否分岐を実行。pytest -q tests/test_schema2_release.py tests/test_session_ledger.py は5合格、追加後の台帳単独4合格、node --test online/contracts.test.mjs は5合格。未完了。次にDB・開始・露出の障害注入と最終回帰。

### DB・開始の中間検証

d8d5db9 で開始直前のR2破損と、DB直接挿入での計画所有者不一致を再現（新規2件とも修正前に失敗）。plans、worker、0002、test-runtime と plans.test を修正し、同じ2件と段階移行を含む対象試験で確認。次は境界の補足試験と全回帰。正式判定前。


### 最終コードの試験開始

7f562747bb3c5317f2d47934abed4924d97a1c96。隔離の DejaVu Sans 環境で旧SVG境界2失敗を再現し、viewBox修正後は同じ2件に合格。npm test --prefix online は16合格、終了0。Python全回帰を実行中。中断時はこのコードから全件を再実行し、独立監査の最終判定を追記する。

## 10. 独立監査の最終判定（2026-12-13 UTC）

job/v4-phase1-audit、実行コード 7f562747bb3c5317f2d47934abed4924d97a1c96。第9節の実行中の試験は終了。Python 405件、Node 16件、両方終了0。C01〜C12合格。以後は文書のみ。変更理由、コマンド、計測値、未確認事項、次の操作は[独立監査](v4-phase1-independent-audit.md)を参照。次回は監査ブランチの最終文書を含むHEADから工程2専用ブランチを作成する。工程2未着手、本番配信保留。
