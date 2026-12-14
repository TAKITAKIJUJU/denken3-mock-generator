# 第2段階の限定差分監査と12月19日の再開

基準は Dots の `job/v4-d-batch-bank-dots` のリモート先頭 `1ec11b908f09930e2c28a0d89c108670bec64d5b`。比較基準は `12154e4c94b585a91c65e41bd68cc1d20978bf3e`。監査は `job/v4-foundation-sol-delta-audit` の独立作業ツリーで実施。保存 SHA とリモート照合は監査ブランチの履歴を参照。

結論は **PASS（既存の隔離テスト14件）／HOLD（専門検算・正式承認・実行隔離）**。

- **A 受領・承認 — 限定 PASS。** [受領・実行・再開](production/pipeline.py#L105)では検算に検算用投影を渡し、採点キーとの比較は呼出側で行う。版・証拠の読み戻しを照合し、通過時もローカル審査待ちで入稿は HOLD。未対応3経路の専門処理は HOLD。検証器の実行隔離と本文・図の暗示判定は HOLD。再開の [証拠の型照合](production/pipeline.py#L189) と [台帳の照合コールバック](../ledger/batch_ledger.py#L207) は、正式承認へ接続する前に用途別の読み戻しを確認する。現行の汎用コールバックには項目名が渡らないため、用途の照合は HOLD。
- **B 欠陥注入・難度 — 限定 PASS。** [欠陥注入](quality/mutations.py#L116)は旧ハッシュ検出と再ハッシュ後の検査、正常対照と検出器異常を別集計。[難度集計](quality/difficulty.py#L114)はハッシュごとに最新 revision を採用し、HOLD の旧推定を補完しない。既存記録の意味的な見逃し3・未実装7は HOLD。
- **C 実行・再開 — 実行入口を確認。** [統合入口](integrated/verify.py#L24)は許可リストの環境と実行時間・出力上限を使う。ネットワーク隔離や信頼できないコードの完全停止は HOLD。[OSS の固定版](oss/README.md)は別環境の既存証拠を利用。再構築は NOT_RUN。
- **テスト。** Python 3.12.14 で下記の統合入口を1回実行。production 9件、quality 5件が PASS、スキップ0件。OSS・追加ベンチ・実教材・履歴・Android実機・本番の再検証は NOT_RUN。
- **影響範囲。** README の再開順を更新し、本メモを追加。コード修正なし。本番、D1、R2、学習履歴、承認済み教材、依存ロックに対する変更なし。

## 12月19日

- **③ 作問** — [経路別の受領と再開](production/README.md)から着手。source/recipe の審査待ちを維持し、未対応の3経路と小問依存は宣言的な IR から設計。
- **④ 独立検算・QA** — [検算用投影と証跡](production/pipeline.py#L147)と[欠陥登録簿](quality/README.md)から着手。別立式、表示物・法令の検算、UNKNOWN、依存する承認の失効、呼出隔離を接続。
- **⑤ 難度・編成** — [難度記録](quality/README.md#f08)と[編成の既存証拠](bench/README.md)から着手。アンカーの版・不確実性、本人評価と観測履歴の分離、制約遵守と候補不足を先に固定。既存1,152件は選択器のローカル検査で、方式比較・Workers CPU・難度校正は HOLD。
- **Dots への引き戻し** — 基礎工事の再開時はこのメモを参照。コードの取り込みは不要。
- **再開** — `tools/bank-foundation` から `python -B -m stage2.integrated.verify --suite production --suite quality`。正式審査は根拠資料と対象版を照合。台帳は同一DB/CASのリース失効から再開し、詳細は [制作 README](production/README.md#接続再開) を参照。
