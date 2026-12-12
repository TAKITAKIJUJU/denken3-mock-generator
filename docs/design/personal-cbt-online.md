# ログインなしのオンラインCBT

接続先は `https://cbt.tshr-admin.com`。Worker `denken3-cbt` と本番履歴D1 `denken3-cbt-history` を使う。公開合成試験は別のD1 `denken3-cbt-smoke` に隔離する。既存の非公開R2 `denken3-private` の `cbt/v1/` にカタログと配信対象の教材を内容ハッシュ名で保存する。切替後も合成試験の履歴は検証専用DBに隔離される。Pythonは封印済みバンクからオンライン配信用データを生成する。従来の受験画面、作問・監査・承認処理、単体HTMLの生成も使える。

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

1. 管理ランナーに対象専用の `CF_ACCOUNT_ID` と範囲を絞った `CF_DEPLOY_TOKEN` を保持する。必要な権限はWorkers編集、D1・R2編集、対象ゾーンのDNS読み取り。Workers Freeと既存R2の無料枠の余裕を確認したら `CBT_FREE_CONFIRMED=true` を設定する。既存契約内の配備として、対象ゾーンとR2が有効であること、対象ホストへの競合登録がないことを確認する。
2. 合成モードで専用Workerを接続し、Android Chromeで2つの独立した保存領域を使用する。片方で保存・再開・採点、もう片方で別人のIDを参照・更新できないこと、復旧コードによる再開、教材ファイルへの直アクセス拒否を確認する。
3. 実環境の合成試験後に `CBT_LIVE_SMOKE_VERIFIED=true` で空カタログへ切り替える。D1バインディングは本番履歴用へ切り替わる。空カタログの画面と履歴一覧を確認する。現行81問・107欄は封印済みの非公開回帰資産として保管し、今回の配信対象は0問とする。将来は一般公開の承認記録と一致する `CBT_PUBLIC_CATALOG_SHA256` を指定し、承認済みの新しいカタログだけを昇格する。

```bash
python -m denken3.online_export --shell-only <release-directory>
node online/deploy.mjs synthetic <release-directory>
# Run live-smoke.mjs with Cloudflare Browser Run, then switch bindings.
CBT_LIVE_SMOKE_VERIFIED=true node online/deploy.mjs empty <release-directory>
```

## バックアップ・切り戻し

- 更新前に専用D1のTime Travelブックマークを記録する。Freeで保持されるのは7日。長期保存にはD1エクスポートを取得して暗号化保管する。一時DBで復元結果を照合する。教材の旧版R2オブジェクトは履歴保持に必要な範囲で残す。 [Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/) · [D1 Export](https://developers.cloudflare.com/d1/best-practices/import-export-data/)
- 障害時は現行の失効判断を含むカタログのままWorkerコードを切り戻す。停止は専用のカスタムドメインだけで行い、R2とD1を保全する。DBの巻き戻し前は対象DBの現時点のバックアップを取り、失われる時間帯を確認する。

## 初回開通記録

- 専用ホストをWorkerへ接続し、HTTPSでの応答を確認した。Workerの `workers.dev` とプレビューは無効。既存のR2バケットは公開開発URL・カスタムドメインともに無効だった。
- Cloudflare Browser RunのPlaywrightを320px・390pxのタッチ設定で実行した。同じ本番ホストから合成教材を受験し、保存、別ブラウザーへの復旧、再開、提出、採点・復習を確認した。復旧前の別ブラウザーで履歴一覧への混入、他者の受験の取得・更新・提出・削除が拒否された。
- 空カタログと本番D1を同じWorkerの版に束ねて切り替えた。切替後に、教材・編成・履歴がいずれも0件、空状態の案内、直接教材パスの404と受験開始の409、noindex、390pxのモバイル相当表示を確認した。Time Travelのブックマーク取得も確認した。Android実機とD1の実巻き戻しは未実施。
- 回帰テスト392件とWorkersランタイムの統合テスト3件が合格した。現行81問・107解答欄を封印済み非公開バンクから読み戻し、従来と同一のオンライン教材マニフェストハッシュになることを照合した。初回の空リリースはCloudflareのデプロイ `6c84fc8d-0b2`。

## Androidからの名前解決調査とHTTPS転送

- Cloudflare APIでゾーンのActive、`byron.ns.cloudflare.com` と `noor.ns.cloudflare.com`、専用ホストのプロキシ付きCustom Domain、Workerの有効状態、専用ホストを含む証明書のActive、SSLモードFullを確認した。Google Public DNS と AliDNS は同じ委任先を返し、CBTホストでAとAAAAを返した。Cloudflareの設定でDNSSECは無効、公開DNSが返す親ゾーンのDSは空で、設定の矛盾は検出されなかった。
- 公開DNSでCBTホストの正引きTTLは300秒。未登録の確認用ラベルのNXDOMAIN応答からSOAの負キャッシュTTLは1,800秒だった。専用レコードは2026-12-12 11:22 UTCに作成された。登録直前のNXDOMAINを保持したリゾルバーであれば、通常のTTLで11:52 UTC前後まで失敗が残り得る。利用端末の実リゾルバーのNXDOMAINは未採取であり、この計算は原因の確定を意味しない。
- Single Redirectsの `denken3_cbt_https_only` は `(http.host eq "cbt.tshr-admin.com" and not ssl)` だけに適用する。HTTPを308で同じホストのHTTPSへ転送し、パスとクエリ文字列を保つ。外部のHTTPクライアントで308と転送先の200を確認した。別ホストを対象に広げる場合は別途承認を扱う。切り戻しではこのルールだけを無効にする。
- 修正後に公開ホストのHTTPSと `/api/courses` が200で応答し、教材・編成・履歴が0件のままであることを確認した。端末ではBraveとChromeの両方で同じ回線からDNSエラーを再現したため、端末や回線が共通して利用するDNS経路を切り分ける。
- 11:41 UTCごろに利用者からAndroid実機で接続が回復したと報告があった。生きていた公開DNS応答とレコード作成直後の時間帯に整合するが、該当回線や端末のキャッシュ履歴を取得していないため、負キャッシュと伝播を区別できなかった。
- 外部検査で、両ネームサーバーへのIPv6疎通、配信先のIPv6疎通、IPv4・IPv6の両方で同じサイト内容、HTTPSへの転送、証明書のホスト名と信頼チェーンを確認した。 [Internet.nlの測定結果](https://internet.nl/site/cbt.tshr-admin.com/4484773/)
