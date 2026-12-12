# ログインなしのオンラインCBT

接続先は `https://cbt.tshr-admin.com`。Worker `denken3-cbt` とD1 `denken3-cbt-history` を専用に用意し、既存の非公開R2 `denken3-private` の `cbt/v1/` に配信対象の教材を内容ハッシュ名で保存する。Pythonは封印済みバンクからオンライン配信用データを生成する。従来の受験画面、作問・監査・承認処理、単体HTMLの生成も使える。

## 履歴と復旧

- 初回の受験一覧で、256ビットのランダム値を永続Cookieとして配る。CookieはSecure・HttpOnly・SameSite Strictを指定する。D1にはそのSHA-256を保存し、答案、履歴、復習、保存・提出、露出履歴を同じ所有者に結び付ける。固定問題を共有するブラウザー同士も受験データを共有しない。
- 自動保存の同値更新は省略し、受験開始と保存・提出の再送を安全に扱う。競合した別の回答は版番号で拒否する。更新時も元の教材版を再開できる。現行バンクから外れた問題は出題・復習を止め、過去の得点記録を残す。
- Android Chromeで受験画面を開き、「ホーム画面に追加」から起動できる。履歴の復旧には、受験一覧の「履歴の復旧コード」からコードを控え、安全な場所に保管する。保存情報を消去したら「復旧コードから履歴を開く」に入力する。これは履歴へのアクセス権そのものなので共有しない。Cookieとコードを両方失うと、本人確認情報がないため個人の履歴は紐付け直せない。復旧操作は別の履歴と統合せず、そのコードの履歴へ切り替える。

## 公開範囲・費用

- Workersは専用ホスト名と既知のパスだけに応答する。workers.devとプレビューを無効にし、noindexとrobots.txtで検索登録を抑制する。教材の内部JSON、バンクの照合キー、原典、監査詳細、他の利用者の記録には公開URLを設けない。解答・解説は提出後に採点対象分を返す。
- 公開前に、問題・図表・解説の公開権限と対象範囲を確認する。現行の本人用合格記録は作問品質の証跡で、一般公開の権限とは別に管理する。本番合成教材の試験後に、確認済み公開範囲のカタログSHA-256を承認記録に残し、その版だけを昇格させる。教材本体はGitHubや公開アーティファクトに含めない。
- APIは接続元IPごとに120回/分、開始・復旧は共通で12回/分に抑える。開始はさらに履歴所有者ごとに24回/時まで。分散したトラフィックに対する厳密な全体上限ではない。Cloudflareのプランと実使用量を確認し、上限に近い場合は専用ホストの公開経路を一時停止する。
- Workers Freeは10万リクエスト/日と10ms CPU/リクエスト、D1 Freeは500万行読み取り/日・10万行書き込み/日。R2 Standardの無料枠はアカウント全体で月間10 GB-month、Class A 100万回、Class B 1,000万回。Freeで枠内なら追加費用0円を想定する。公開後の使用量と本番CPUは実測が必要。 [Workers料金](https://developers.cloudflare.com/workers/platform/pricing/) · [D1料金](https://developers.cloudflare.com/d1/platform/pricing/) · [R2料金](https://developers.cloudflare.com/r2/pricing/)

## 開通と更新

1. 管理ランナーに対象専用の `CF_ACCOUNT_ID` と範囲を絞った `CF_DEPLOY_TOKEN` を保持する。必要な権限はWorkers編集、D1・R2編集、対象ゾーンのDNS読み取り。Workers Freeと既存R2の無料枠の余裕を確認したら `CBT_FREE_CONFIRMED=true` を設定する。実アカウントでは対象ゾーンが有効、専用ホスト未登録、既存R2の公開ドメインなしを確認済み。接続の請求読み取り権限は403だった。
2. 合成モードで専用Workerを接続し、Android Chromeで2つの独立した保存領域を使用する。片方で保存・再開・採点、もう片方で別人のIDを参照・更新できないこと、復旧コードによる再開、教材ファイルへの直アクセス拒否を確認する。
3. 実環境の合成試験が完了したら `CBT_LIVE_SMOKE_VERIFIED=true`、公開承認記録と一致する `CBT_PUBLIC_CATALOG_SHA256` を設定して昇格する。既存のプライベート版と承認条件を維持する。

```bash
python -m denken3.online_export <sealed-bank> <private-export> --teaching <private-teaching-edition>
node online/deploy.mjs synthetic <private-export>
# Re-export the approved bank after running the live synthetic acceptance.
python -m denken3.online_export <sealed-bank> <private-export> --teaching <private-teaching-edition>
node online/deploy.mjs promote <private-export>
```

## バックアップ・切り戻し

- 更新前に専用D1のTime Travelブックマークを記録する。Freeで保持されるのは7日。長期保存にはD1エクスポートを取得して暗号化保管する。一時DBで復元結果を照合する。教材の旧版R2オブジェクトは履歴保持に必要な範囲で残す。 [Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/) · [D1 Export](https://developers.cloudflare.com/d1/best-practices/import-export-data/)
- 障害時は現行の失効判断を含むカタログのままWorkerコードを切り戻す。停止は専用のカスタムドメインだけで行い、R2とD1を保全する。DBの巻き戻し前は対象DBの現時点のバックアップを取り、失われる時間帯を確認する。
