# 電験三種 CBT — 事前一括生産・引き継ぎ

**限定差分監査・12月19日再開メモ**: [監査結果と着手箇所](stage2/delta-audit-20261214.md)。
**12月19日向け第2段階**: [作問・検算基盤](stage2/production/README.md)、[欠陥注入・難度](stage2/quality/README.md)、[隔離OSS環境](stage2/oss/README.md)、[編成・供給評価](stage2/bench/README.md)、[一括検証](stage2/integrated/README.md)。これらは本番へ組み込まない。
**12月14日追補：固定版の新規オフライン再構築に成功。** [取得方法と再検証結果](integration/clean-rebuild.md) が旧HOLDより新しい証拠です。

## 現在使う表と、まだ使わない表

- 本番の受験時は既存 Worker・D1・非公開 R2 を使用。受験ボタンは承認済み教材を編成するだけで、PythonやAIを起動しない。新しい作問ジョブやマイグレーションを本番へ追加しない。
- `ledger/` は制作側だけで使う SQLite。候補の受領、版本、有限の作業枠、リース、中断再開、提出証跡、CAS 読み戻しを扱う。最高状態は審査待ち。学習履歴の D1 とは別データベース。
- `contracts/` は後任が安全に拡張できる暫定 IR。既存の受験契約を置換しない。作問側と検算側の境界は分け、検算入力から正答・解説を外す。模擬判定器や形式試験は承認ではない。
- `adapters/` は候補ライブラリの隔離検証。既存の依存ロックは変更していない。ライブラリによる計算一致は実教材の専門承認を意味しない。
- `integration/` はオフライン再構築、インストール済みファイルの RECORD 検証、公式公開資料のハッシュ台帳。公式28 PDFの取得元とハッシュのみ。問題、解答、全スキャン、利用権限は収録しない。
- 手動／既存のオフライン編成・登録経路は `tools/empirical/{inspect-supply,merge-multiple,assess,replay,refusal-check}.mjs`。その審査には独立担当から伝達されたダイジェスト、候補・プロファイル・権限証拠が必要。SQLite の状態やIRの出力を直接R2登録や承認に変換しない。

## 最初に読むコード

|課題|既存実装|引き継ぎ|
|---|---|---|
|共通の出題・課程契約|`online/contracts.mjs`, `online/completion-shapes.json`, `online/theory-shape.json`|実素材の課程定義をバンク内でハッシュ固定。古いfixtureで基準日を置換しない|
|作問|`denken3/` の既存エンジン、`denken3/hybrid_bridge_family.py`|式と回路・図を別個に観察。構造の独立性を数値の違いで水増ししない|
|編成|`online/empirical-d.mjs`, `online/empirical-runtime.mjs`|採用済み筆記回の同時制約を維持。CBT非公開問題を取得・復元しない|
|利用履歴|`online/personal-generation.mjs` ほか|所有者の直近14日・最大4回のみを参照。未確認Uは未確認のまま|
|独立形式・欠陥試験|`tools/empirical/` と `tools/bank-foundation/contracts/`|形式と専門審査を分ける。例題の値を Git テストに入れない|
|本番配信|Worker のソース参照版と既存非公開 R2|版の全バインディングを厳密継承。旧許可版で開始済みの復帰を維持。ロールバックは旧Worker版のみ、D1を巻き戻さない|

## 再構築と復旧

依存関係は本体の `requirements.lock` と `online/package-lock.json` を正本とする。Wheels・npm キャッシュを準備したときだけ
`integration/rebuild-offline.sh REPO /abs/FRESH_TARGET /abs/WHEELS /abs/NPM_CACHE` を実行する。
自動ダウンロード、外部AI、GitHub Actions、課金リソースの起動は行わない。途中停止は `.incomplete` のまま残り、別の作業先でやり直す。既存 venv の項目・RECORD一致は、ホイールからの新規構築とは別の検証である。D1や承認済みの本体は消さない。

固定ホイールからの再構築・共存確認は上記の記録を再利用する。12月19日は、(1) 作問と異なる推論経路で独立検算、(2) 一意性・図・法令基準日・教育品質の審査、(3) 審査後に不足枠へ承認済み教材を追加、の順に進む。新モデルを用いても品質保証を自動承認に置き換えない。原本・利用権限の根拠が欠けた素材はHOLD。高度な回路変形、逆問題、法令論理、難度推定の新実装は次工程とする。
