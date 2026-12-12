# 電験三種総合学習システム v4 工程1 進捗台帳

- **現在の工程状態**: **未完了（Checkpoint 1：環境構築・仕様保存完了、Step 2 旧DB移行検証・Step 3 独立署名接続が未完了）**
- **作業ブランチ**: `job/v4-phase1-antigravity`
- **起点ブランチ**: `job/source-catalog` (`10c636d99f103b279ff3ae2952194391ce7fbeb2`)
- **引き継ぎ基準 SHA（前任 Codex `job/v4-phase1` HEAD）**: `c4e9ec2f547aa9c1bd0bcf11260bf1dc507b78b2`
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

---

## 3. テスト実測ログ（Checkpoint 1 時点）

| 実行対象・時期 | コマンド | 実測結果 | 対象コード版 |
|---|---|---|---|
| Workers 統合ベースライン | `npm test --prefix online` | **8 passed, 0 failed, 0 skipped** (22.9s) | `c4e9ec2f54` |
| Python 初期ベースライン（R2・fontconfig前） | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a` | 390 passed, **2 failed**, **5 skipped** (190.87s) | `c4e9ec2f54` + `setup-phase0.sh` 仮修正 |
| 対象再確認（R2・fontconfig 対処後） | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/test_browser.py tests/test_catalog_backup.py -q -r a` | **38 passed, 0 failed, 0 skipped** (26.28s) | Checkpoint 1 作業ツリー |

---

## 4. 付録B 受入条件の対応状況（Checkpoint 1 時点）

| 項目 | 状態 | 根拠・残作業 |
|---|---|---|
| 1. 試験回台帳・公式規則 | 一部実装済・**追試験残** | `denken3/session_ledger.py` 実装済。Step 2 で電力/法規プロファイルと競合/欠損テストを拡充予定。 |
| 2. 由来・公開判定・独立署名 | **未完了（最重要）** | `online/contracts.mjs` は合成（`synthetic-ready` / `synthetic-pass`）まで。既存の `Registry`・`verify()` 4部品ハッシュ・`audit_key`・`DENKEN3_RELEASE_TRUST` Ed25519 分離署名・失効伝播と Schema 2 の接続を Step 3 で実装・検証予定。 |
| 3. 受験計画・再承認・固定化 | 実装済・**署名時再検証残** | `online/plans.mjs` / `online/worker.mjs` 実装済。Step 3 で署名付きカタログへの計画作成後失効・署名偽造拒否を接続予定。 |
| 4. 露出・閲覧・採点スナップショット | 実装済・**旧DB移行時確認残** | `0002_plans.sql` / `online/plans.mjs` / `personal-practice.js` 実装済。Step 2 で旧 `exposures` 引継と旧履歴 `snapshot=NULL` 維持を検証予定。 |
| 5. 非同期生成との接続契約 | 実装済（D1台帳契約） | `generation_jobs` スキーマ・`stage`/`kind`/`reason`/`retry_of`/`plan_id` 定義済。 |
| 6. D1 移行・既存資産維持 | **未完了（要検証・補強）** | `0001 -> 0002` の段階的追加マイグレーション実測、旧履歴保持・中断再開・復旧、および `plans` 所有者復旧が未検証（Step 2 で実装・検証予定）。 |
| 本番隔離ガード（`ISOLATED="yes"` / `deploy.mjs`） | 実装済・**明示テスト残** | `online/worker.mjs`・`online/deploy.mjs` に実装済。Step 2 で明示的拒否テストを追加予定。 |
| 最終全件回帰・ブラウザ縦断 | **未完了** | Step 2・Step 3 完了後に Step 4 で `npm test --prefix online` および `pytest -q -r a` 全件（0 fail / 0 skip）を実行予定。 |

---

## 5. Checkpoint 1 変更ファイル・残作業・再開操作

- **Checkpoint 1 変更/追加ファイル**: `setup-phase0.sh`, `AGENTS.md`, `.gitignore`, `docs/design/v4-requirements.md`, `docs/design/v4-phase1-progress.md`
- **残作業**:
  1. **Step 2**: `online/test-runtime.mjs`（段階移行・`RELEASE_TRUST`・`ISOLATED` 指定対応）、`online/worker.mjs`（`/api/recover` の `plans` 所有者対応）、`online/migration.test.mjs`、`tests/test_session_ledger.py` 拡充、`online/contracts.test.mjs`（電力/法規・保護ガード）拡充。
  2. **Step 3**: `online/contracts.mjs` / `online/plans.mjs` / `online/worker.mjs` の Ed25519 SPKI 独立署名検証と `Registry` 連携、`denken3/schema2_release.py`、`tests/test_schema2_release.py`・`online/contracts.test.mjs`・`online/plans.test.mjs` 拡充。
  3. **Step 4**: 最終全件テスト（`npm test --prefix online` & `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a`）の完走・0 fail / 0 skip 確認、本台帳の最終更新、commit/push。
- **中断時の再開操作**:
  ```bash
  git checkout job/v4-phase1-antigravity
  bash setup-phase0.sh
  npm ci --prefix online
  ```
