# CP31 進捗台帳 — 過去問105回オフライン対応＋通信復帰同期（分離コミット）

- **対象ブランチ**: `cp31/sync-offline-20261225`
- **親コミット（同期修復独立完了）**: `ddfcb1053cf8e83b1ceb675e6baa5f8e0622c718`
- **基準コミット（本番 CP28 相当）**: `e8f694ad416739ad8a36856c8fbc4e9f476e080e`
- **本番環境への変更**: ゼロ（Worker / D1 / R2 いずれも変更ゼロ）

## 実装内容（STEP 4 / STEP 5）
- `online/offline-past.mjs`（新規：過去問マニフェスト／パック生成、オンライン完全一致採点 `offlineGrade`、バージョン固定オーナー限定 Service Worker `/cp31-sw.js` 生成）
- `online/worker.mjs`（オーナー専用 `/api/offline-past/manifest`, `/api/offline-past/pack`, `/api/offline-past/sync` 追加、冪等リプレイ・409競合隔離・`resumeOnly` 旧版ピン固定採点）
- `online/personal-entry.mjs` / `online/guest-entry.mjs`（新規3 API の未認証 401 遮断、認証済みオーナー限定 `/cp31-sw.js` 配信・未認証 404）
- `denken3/personal_web.py`（オンライン HTML CSP に `worker-src 'self'` 追加、静的オフライン書き出しは無変更）
- `templates/personal-practice.js` / `templates/personal-practice.html.j2`（IndexedDB `denken3-offline-past-v1` + `localStorage` 未同期ミラー、個別/科目別/全105回取得＆容量表示、未取得回無効明示、オフライン受験＆ローカル採点・復習、再起動後保持、復帰時自動・手動同期、教材キャッシュ削除時の未同期結果保持）
- `online/personal-test-runtime.mjs` / `online/test-runtime.mjs` / `online/deploy.mjs`（`offline-past.mjs` モジュール追加）
- `online/offline-past.test.mjs` / `online/cp31-offline-browser.py`（Node/Miniflare テスト 3件 + Chromium 360×780 白背景オフライン E2E 8項目）

## 検証結果
- `node --test online/offline-past.test.mjs`: **3/3 PASS**
- `node --test online/*.test.mjs`: **284 PASS / 0 FAIL / 8 SKIP**（292テスト全通過）
- `python3 online/cp31-offline-browser.py`（Chromium 360×780 白背景・HTTPS・SW・IndexedDB・2端末）: **8/8 PASS**（両端末 JS エラー 0件）
- `python3 online/cp31-sync-browser.py`: **6/6 PASS**（回帰ゼロ）
- `python3 -m pytest -q tests/test_production_cbt.py tools/specialist/test_review_tabs.py`: **25/25 PASS**
- `personal_web` 依存 Python 回帰（`test_completion_mobile.py` 等 8ファイル）: **88/88 PASS**
- `tools.production_cbt.build([], [])`: **27モジュール**（`history-rescue.mjs`・`offline-past.mjs` 自動バンドル確認済）
- 過去問105回機械検査（CP28本番実データ）: **105回 / 1,479大問 / 1,776採点欄 / R2欠損 0件 / 合計約 4.4 MB**

## 残 HOLD
- 実 Android 2台（AQUOS R6 / Moto g53j）での実機検証・既存結果救済
- CP28/29 既知 Python 環境 HOLD 5件（ルールに従い HOLD 維持）
- Codex 独立最終監査（STEP 5B）およびオーナー承認後の統合・本番反映
