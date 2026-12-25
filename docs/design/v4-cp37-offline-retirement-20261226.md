# CP37 オフライン過去問のみ停止（オーナー変更希望 2026-12-26 JST）

基準 CP36実稼働 c6f2a0f8-0fd8-4992-aa66-80916068ddba / code 63277e783372d4f5005dc4de801d8c111be43c85 / 台帳 b177e9574adfe85f49f1d39f0ac2eddc1fc296c7。
新規ダウンロード（manifest/pack）を本人認証後410にし、ホームの管理・開始・オフライン棚を廃止。既存Service Workerは次回オンライン更新で自身のシェルのみ削除し登録解除。IndexedDB教材・旧未送信結果・未提出回答は削除しない。旧結果の同期APIを救済専用として残し、IDB-onlyの結果・旧ドラフトを検出・JSON保存可能。オンライン受験の永続再送、PIN/パスキー、履歴共有と分離履歴救済は継続。
CP34/35・105回教材・現行模試・採点・23 bindings・D1/R2を変更しない。適用するDB migrationなし。正式STEP5B・実機確認・既知Python環境HOLD5は未完了のまま。
Node関連13PASS/1既存SKIP、Chromium端末間同期6/6、停止・旧データ保全4/4（360x780 白）。固定リリースenvelope一致、28 module中25同一。事前3 DB 暗号化バックアップ（owner-only Drive 1vyNVkc6CWPs_aR9dw5hoS27cb8HLi1mg、SHA-256 72c97d0eb87623d6d48c997b4397ad05cc32413a1057e593e8bad7ae3c5a2de5）実読み戻し・復号整合・SQLite integrity/FK PASS。切戻し CP36。実Androidの既旧タブはオンライン再読込を案内し、キャッシュ消去を要求しない。

## 実稼働確定
Worker 1c94cf5f-8ca7-4272-ad7d-a2ce88cfe96d 100%、deployment 63137fc9-5564-4382-8a4b-b07dd13766ea、固定コード 8ab2fb2e93b90fd02d36adfd819465a8c35858d3、切戻し c6f2a0f8-0fd8-4992-aa66-80916068ddba。実28 modules完全一致・23 bindings/runtime同一、未認証18スモーク合格。非公開証跡ZIP https://drive.google.com/file/d/1bmHTqDMB6FtF3B_cN6b-EZQHsihLHzlt/view、SHA-256 237cea7507a42fb5004e7e301dd2f128ab67f2f452b20fe16ea113447ebf140c 実読戻し一致。今後の作業はCP37を基準にし、オフライン機能を再導入しない。Android端末でのオンライン再読込は本人確認事項。
