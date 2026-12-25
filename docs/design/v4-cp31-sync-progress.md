# CP31 進捗台帳 — 端末間履歴同期修復（独立完了コミット）

- **対象ブランチ**: `cp31/sync-offline-20261225`
- **基準コミット SHA**: `e8f694ad416739ad8a36856c8fbc4e9f476e080e`（`origin/cp28/presentation-only-candidate-20261225`、本番 CP28 相当）
- **本番環境への変更**: ゼロ（Cloudflare Worker `c701e557-3b69-4134-939b-0c781204f2d8` / D1 / R2 いずれも読み取り専用のみ）
- **保護境界**: `origin/main`・`origin/phase1-past-cutover`・`origin/v2.5/engine-foundation`・`tools/phase2a_dot.py` 未変更、強制 push なし、CP29 未マージ、CP25/27 未承認教材の混入ゼロ

## 確定原因（STEP 1）
- D1 の履歴は `owner = sha256(__Host-cbt_session)` でパーティション分離されている。
- パスキーログインは `__Host-cbt_session = PERSONAL_HISTORY_KEY` を設定するが、旧 PIN ログイン（`/private-login`）は `__Host-cbt_private` のみを設定し `__Host-cbt_session` を整列していなかった。
- 本番 D1（`e4a63804-555d-4f71-bb62-a2c26ddd7eeb`）読み取り専用照合により 2 パーティション分離を確認（共有 `3a0e3bd99f42`: 5件・採点済2件 / 分離 `36d87072e467`: 16件・採点済1件、ID/Nonce 衝突 0件、ゲスト DB 0件）。
- 併発弱点：`api()` タイムアウト不在、永続未送信キュー不在、`/api/save` ACK 消失後の `/api/submit` 409、認証失効の不可視。

## 変更ファイル（同期修復独立コミット）
- `online/history-rescue.mjs`（新規：同期状態診断・無害化JSONバックアップ・突合分類・トリガー適合統合SQLドライラン生成）
- `online/personal-entry.mjs`（PINログイン共有Cookie同時発行、未設定時Cookie永続化、`/api/sync-status`・`/api/history-export`・`/api/sync-align` 追加）
- `online/guest-entry.mjs`（新規3APIの未認証 401 遮断）
- `online/worker.mjs`（`/api/save` ACK消失後の `/api/submit` および並行二重提出の冪等応答）
- `online/personal-test-runtime.mjs`（`runtimeModules` に `history-rescue` 追加）
- `templates/personal-practice.js` / `templates/personal-practice.html.j2`（通信タイムアウト、永続未送信キュー、認証期限切れ表示、分離パーティション警告＆バックアップ/共有切替UI）
- `online/owner-auth.test.mjs` / `online/sync-rescue.test.mjs` / `online/cp31-sync-server.mjs` / `online/cp31-sync-browser.py`
- `docs/design/cp31-migration-proposal-0011.sql`（追記専用マイグレーション案のみ・本番未適用）

## 検証コマンドと実測結果
- `node --test online/sync-rescue.test.mjs`: **3 PASS / 0 FAIL**
- `node --test online/*.test.mjs`: **281 PASS / 0 FAIL / 8 SKIP**（CP28 基準 278 + 新規 3）
- `python3 online/cp31-sync-browser.py`（Chromium 360×780 白背景・HTTPS・2独立コンテキスト）: **6/6 PASS**（Device A エラー 0件）
- `python3 -m pytest -q tests/test_production_cbt.py tools/specialist/test_review_tabs.py`: **25 PASS / 0 FAIL**
- 全 Python テスト（178 ファイル・4並列シャード＋依存追加後再検証＋単独再確認）: **全ファイル実行完了・新規失敗 0件**（CP28/29 既知環境 HOLD 5件はルールに従い HOLD 維持）
- `tools.production_cbt.build([], [])`: 26 モジュール自動バンドル確認（`history-rescue.mjs` 含有確認済）
- `docs/design/cp31-migration-proposal-0011.sql`: SQLite `0001..0010` 上ドライラン適用 `quick_check=ok`, `foreign_key_check=[]`

## 残作業・次の操作
1. STEP 4/5：過去問105回オフライン対応＋通信復帰同期を別コミットとして実装・検証（未完なら HOLD 分離）。
2. CP31 成果物 ZIP（`CP31_AG_SYNC_OFFLINE_20261225.zip`）生成・CRC/SHA 照合・非公開 Drive アップロード＋読み戻し SHA 検証。
3. 実機2台（AQUOS R6 / Moto g53j）の既存履歴救済と動作確認（本人実機確認まで HOLD）。
4. Codex による CP25〜31 独立最終監査（STEP 5B）およびオーナー承認後の統合・本番反映。
