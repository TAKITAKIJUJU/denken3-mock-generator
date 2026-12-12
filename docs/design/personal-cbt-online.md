# 本人用CBTのオンライン運用

対象は `https://cbt.tshr-admin.com`。専用Worker `denken3-cbt` とD1 `denken3-cbt-history` を使い、教材は既存の非公開R2 `denken3-private` の `cbt/v1/` に内容ハッシュ名で保管する。HTMLはWorkerから認証後に配信する。既存テンプレートを時間制限・選択B・見直し・復習に使う。作問や承認処理は引き続きPythonで行い、単体HTMLの生成も利用可能。

## 版と保存

- Pythonは既存の封印済みバンクと解説版から配信用オブジェクトを生成する。Workerは取得時にSHA-256を確認する。解答・解説をブラウザーへ返すのは採点確定後の採点対象欄に限る。
- D1は受験時点の教材ハッシュと出題順、回答、見直し、選択B、締切、採点結果を保持する。作成は再送に対して冪等で、保存は版番号が一致する場合だけ更新する。締切はサーバー時刻で扱う。ブラウザーを閉じてもD1に保存済みの回答から再開できる。
- 新しい教材は新規ハッシュで配信する。再開と復習は受験時の内容を使う。現行バンクから失効した問題を含む受験は得点記録を残し、問題・解説の再表示を止める。R2の旧オブジェクトは履歴の保持期間中に必要。
- 固定、シャッフル、可変編成の選択肢を提供する。初見優先は問題IDとファミリーの露出履歴を使い、同じファミリーや相互に除外される問題を1受験に含めない。オンラインの履歴はD1に新設され、以前の単体HTMLの履歴は元のブラウザー保存領域で開く。

## 費用とCloudflare上の状態

Freeの目安はWorkersが10万リクエスト/日と10ms CPUの上限、D1が1日500万行読み取り・10万行書き込み、合計5GB。R2 Standardのアカウント全体の月間無料枠は10GB-month、Class A 100万回、Class B 1,000万回。既存のR2利用量と合算して判断する。Cloudflareの本番実測前は、CPU・利用量ともに無料で収まる保証はない。課金設定・契約の確認にはアカウント側の情報が必要。 [Workers料金](https://developers.cloudflare.com/workers/platform/pricing/) · [D1料金](https://developers.cloudflare.com/d1/platform/pricing/) · [R2料金](https://developers.cloudflare.com/r2/pricing/)

ゾーンは有効で、対象ホストのDNSは未登録、対象のWorker・D1は未検出だった。既存R2の管理公開URLは無効。Access APIは403 `access.api.error.not_enabled`、請求プランのAPIは403 `billing:read` を返した。

## 初回開通と更新

1. AndroidでCloudflareダッシュボードの **Zero Trust → Enable Access** を開く。Freeの範囲で初期設定を完了する。既に使える場合は、管理者のアカウントで **Access → Applications → Add an application → Self-hosted** から対象のホスト名全体を登録する。Allowルール1件で本人のメールアドレス1件を許可し、サインイン方法は既存の本人用IdPかOne-time PINを使う。メールアドレスはCloudflareまたは管理ランナーのシークレットで設定する。
2. 配信前にWorker・D1のプランと既存R2の利用量を確認する。管理ランナーでは `CF_ACCOUNT_ID`、`CF_DEPLOY_TOKEN`、`CBT_OWNER_EMAIL`、確認後に `CBT_FREE_CONFIRMED=true` を用意する。トークンは対象アカウント・ゾーンに範囲を絞り、Accessの読み取り、Workers編集、DNS読み取り、D1・R2の編集に必要な権限のみを与える。ログ出力やトークンの入力にはリポジトリやチャットを使わない。
3. 下記の合成モードでデプロイする。デプロイ処理はAccessの設定を事前照合し、DNSの競合、R2公開、既存オブジェクトの不一致を検出したら停止する。Workerで署名・発行元・audience・期限・メールを検証し、JWTを受け付けるのは専用ホストだけ。workers.devとプレビューを無効にする。未認証の画面・API、別アカウント、別ホスト、R2直アクセスを実ホストで確認する。
4. Android Chromeで合成問題を開き、入力→中断→Chromeを閉じる→再開→提出→復習を確認する。確認後に `CBT_LIVE_SMOKE_VERIFIED=true` を設定し、個人用の版を反映する。Chromeのメニューから「ホーム画面に追加」で起動できる。実教材を開く前の端末試験には合成教材を使う。

```bash
python -m denken3.online_export <sealed-bank> <private-export> --teaching <private-teaching-edition>
node online/deploy.mjs synthetic <private-export>
# Live synthetic authentication and acceptance must be completed before promotion.
python -m denken3.online_export <sealed-bank> <private-export> --teaching <private-teaching-edition>
node online/deploy.mjs promote <private-export>
```

初回から本番教材のオブジェクトをGitHubやActions artifactsに入れず、配信用ワークディレクトリを非公開保管する。GitHubではコード・SQL・運用手順を管理し、デプロイしたコミットを記録する。CLIによるデプロイは現在ローカル検証段階。

## 回復と切り戻し

- 毎回のデプロイ前にD1のTime TravelブックマークをUTC時刻とともに運用記録へ残す。Freeは7日。長期バックアップが必要ならCloudflareのD1 Exportで `denken3-cbt-history` のSQLを取得し、暗号化した本人用保管先に保存する。バックアップから一時DBへ復元し、件数と合成テストの受験IDで読み戻しを確認する。 [Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/) · [D1 Export](https://developers.cloudflare.com/d1/best-practices/import-export-data/)
- Workerに障害がある場合は、現行HOLD状態を反映したカタログを使って前のコード版へ戻す。過去カタログへ戻す場合は現在の失効条件と照合する。停止が必要な場合は専用Accessアプリのポリシーで接続を遮断し、D1とR2を保全する。
- D1の巻き戻しには停止と別途承認が必要。実行直前のエクスポートを暗号化保存し、失われる可能性がある時間帯を確認してから対象の専用DBだけを復旧する。確認には合成データまたは採点結果の件数を使う。
