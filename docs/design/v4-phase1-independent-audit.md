# 工程1 独立監査

**2026-12-13 UTC 最終判定　PASS**　隔離工程1正式完了。C01〜C12を満たし、既知のCritical・Highおよび必須条件を破る未解決事項なし。工程2移行可。本番配信は保留。

対象 TAKITAKIJUJU/denken3-mock-generator、監査ブランチ `job/v4-phase1-audit`。監査開始時点は未判定。
起点 `10c636d99f103b279ff3ae2952194391ce7fbeb2` → Codex `c4e9ec2f547aa9c1bd0bcf11260bf1dc507b78b2` → Antigravity `db4410ea7a4df202bb9bde20333ae7d2d31baaf7`。
git ls-remote、merge-base、rev-list --left-right --count で共通祖先 c4e9ec2、0/4、15ファイル差を確認。cb011ba 以降は進捗台帳のみ。main は 9658c2a。対象に .github/workflows なし。
旧ツリーの theory/release.py、test_theory.py、test_session_ledger.py の未コミット72行は元の場所に保全。承認と移行は後任実装と重複するため一括移植せず、別 worktree を clean で開始した。旧試験結果は合否に使用しない。
AGENTS、v4正本・台帳、正式原本全文（SHA-256 5ad4dbf6125e7dc371cfce9475fa47ccfc804c9dbee286f91091c9a56097719b）、v3.1・優先訂正、運用・監査・復元記録とREADMEを照合。旧4科目・年数・Access前提はv4を優先する。

## 初回再現

- db4410e の build_signed_catalog にて、隔離用Registryの最初の本文権利から evidence を除いてテスト鍵で署名しても approved。署名者が欠落を発見できないと公開権限判定が成立する。Critical。実配信は隔離ガードの外。
- 同じキー集合 2、10、U+10000、U+FF21 で Python と JS の正準順が不一致。Medium。
- 次の操作は署名境界、DBと受験経路の検査・修正、C01〜C12の全件回帰と判定。

## 監査記録

以下は db4410e に対する指摘。行番号は修正後の 7f56274。実際の権利・専門監査の発行は一切行っていない。

|重要度・根拠|条件、旧動作と影響|修正・証拠|
|---|---|---|
|Critical 公開権限、schema2_release.py 202、contracts.mjs 189|本文の evidence 欠落を上記のとおり再現。旧処理は不明を示す英文で根拠を代用し、別版への転記時にも対象を自動で付け直した。|d8d5db9。未承認プレビューで得る target、version、sourceHash と明示根拠の一致を要求。不明・空白・旧代替文はHOLD。test_schema2_release、contracts.test の再署名拒否。文面の真偽は運用審査が必要。|
|High 専門承認・対象版、schema2_release.py 115,288|通常の Registry.review は必須項目を検査するが、読戻しは承認イベントの欠損時に文字列を補い、別候補のイベントも突き合わせなかった。破損DBに対する防御不足。旧発行器は入力順と承認済み配列を比較せず、追加memberの再検証もなかった。|ProblemReview を再構築し、対象SHA、作問者との分離、判定、独立解答、監査入力、現行依存を照合。採点規則・科目・配列・枠を検証。署名検証と書出しをRegistry読取トランザクション内に収めた。異なる承認イベントと欠損の注入、逆順、extra_members、親失効をテスト。|
|High 開始の原子性、plans.mjs 34、worker.mjs 237|d8d5db9 で計画後に隔離R2の1オブジェクトを破損させると503でも受験1件が残った。時計と露出が先行。|05b4550。開始直前に現行判定とR2ハッシュ読戻しを行い、同じ読み取り結果を表示。障害時は受験・露出0、復旧後に同一nonceで開始。plans.test。|
|Medium 所有者、0002_plans.sql 59–76|API経由の越権は再現なし。DB直接挿入では他所有者のplan_idを持つ受験が成立した。|05b4550。所有者・計画本体の一致と固定後の変更禁止をトリガーで保証。異所有者の受験・再試行・完成計画を拒否。migration.test、plans.test。|
|Medium 正準化・署名範囲、contracts.mjs 32,70,218、worker.mjs 208,230|整数風キーと補助文字の順序差を実測。旧署名対象外のdrillsが一覧へ反映され得た。既存計画に署名経路の明示がなかった。|Unicode符号位置順、UTF-8、正規化なし、安全整数。Pythonは浮動小数を許可しない。JSは孤立サロゲートや非安全整数を拒否。Schema 2は空drillsのみで一覧の編成欄も空。認可種別を固定し、既存計画はauditの有無で識別。Python/Node正準一致、未署名欄・鍵混入・誤鍵・目的・署名形式の検査。|
|Medium 台帳・既見、session_ledger.py 16,35、plans.mjs 34,79|旧判定は原典位置が小問限定でも親の解答欄数が一致すると matched になり得た。旧履歴で観測できなかった原典位置は既見なしと区別できなかった。|年度と既知の期IDを確認し、小問限定や複数候補を未照合に留める。旧露出ありで原典位置の既見が不明なら prior.source=NULL、他軸にも既見がなければ first=null。台帳と移行試験。|
|Medium SVG、circuits.py 171、setup-phase0.sh|7f56274直前のブラウザで、プロセス限定のDejaVu Sans設定時に320/412pxの両方で左端境界を超過。前任のユーザー全体へのフォント優先設定は他アプリにも作用し、異なる端末の余白不足を解消しない。|左右各17単位をviewBoxに追加し、セットアップによるユーザー設定書込みを削除。既存設定ファイルは操作せず。同一の tests/test_browser.py -k orthogonal が2失敗→2合格（3.83秒）。図と検証器ハッシュ変更により関連する旧承認は再審査が必要。|
|Medium 試験の証明範囲、deploy.mjs 46、test_schema2_release.py|旧配備試験は前提不足とソース文字列のみで、該当分岐の到達証明がなかった。|ローカル形式検査を最初の通信より前へ移動。ダミー設定と通信禁止の子プロセスで該当例外を検証。Nodeブリッジは一時mjsのファイル実行を維持、タイムアウト時は自分のプロセス群だけを終了。内部停滞原因は断定しない。|
|Low CBTと記録|隔離模試をラベルから部分演習と判定する場合があった。進捗第4節が後続実績と混在。|personal-practice.js 225 で検証用と明示し、進捗は時点を分離。|

## 契約上の境界と再現方法

- 根拠は v4-requirements 第2部。既存の独立検算・Registryの現行版、依存、承認イベント、verifyの4ハッシュを起点に、project_question が表示順を維持し正答位置を導出する。問題図と解説図、選択肢ID、解説、採点を表示版でもハッシュ化。署名対象は purpose、schema、courses、retained、members、enemies。Workerは外部設定のEd25519 SPKI公開鍵を使う。署名者の独立性・資料の適法性を暗号だけでは証明できない。試験鍵・合成審査は実承認として利用不可。
- 署名付きRegistry経路は現行の作問済みD相当に限定。A/Cの原典回・位置、Cの元版・レシピを合成で検証する。署名だけの official-match / approved-match は実原典との同一性を証明できないため、独立照合が接続されるまで署名付きA/CはHOLD。任意の旧memberをPython発行器へ渡して再署名することも停止。Workerでの検証済みretained継続は隔離試験あり。異版をまとめる実運用では旧版も現行権利・Registryに再照合する処理が必要。
- 現行性は各要求が読む CATALOG の時点。Registryの失効は更新した署名済み台帳を使用して反映する。WorkerがPython DBを直接監視する仕組みはない。古い正常署名を管理者が再投入する場合の世代巻戻し防止、鍵更新、時限失効、実R2での旧オブジェクト維持は本番前の別ゲート。秘密・原典・正答・監査詳細は返さず、採点後の採点対象に限定して復習を返す。
- 所有者は匿名Cookieのハッシュ。復旧は同じ所有者の秘密を再設定し、旧端末を失効させない。コードを持つ人は同じ所有者として扱われる。開始で全問を露出、通知の初回のみ閲覧、通知欠落は未確認。初見は当サイトの観測範囲のみ。選択未確定での手動提出は拒否し、期限切れなら候補欄を unselected と記録する。活動時間は null。
- 0001のみのDBに今回の0002を一度適用。隔離D1ではバッチ実行し、quick_check、foreign_key_check、列・4表結合、旧データ比較を行う。quick_check は integrity_check と同等ではない。旧試作0002や途中失敗DBに重ねて適用しない。列・索引・トリガーを検査し、不一致なら停止してバックアップから隔離複製を作り、差分移行または復元を別途検証。配備前検査でも3トリガー欠落を拒否。実D1の移行とTime Travelは未実施。
- Bの横断原典位置、E/Fの部分演習、変種生成や新規作問の実行、ジョブ状態遷移の運用、分析画面は後続。現状は4種別を表現し、実働は同期で合成計画を準備しreadyを記録するまで。公開の高コスト起動APIはない。

## 最終実測

実行コード `7f562747bb3c5317f2d47934abed4924d97a1c96`。以後の変更は文書のみ。各起動時に git rev-parse HEAD を記録し、標準出力と標準エラーをローカルの別ログへ直接保存。終了直後に $? を取得してから時間とSHA-256を計測した。

|リポジトリ直下のコマンド|合格|失敗 / skip|終了|実時間 / 内部計測秒|
|---|---:|---:|---:|---:|
|npm test --prefix online|16|0 / 0|0|69.644 / 69.015392|
|PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a|405|0 / 0|0|185.747 / 184.58|

- Node cancelled・todo 0、Python xfail・xpass・error 0。タイムアウトなし。node.log SHA-256 106eeba7eb1ee4e36411dfc59b636f833e45a62e2011ba9234e83d6fcd3b8ea3、python.log 77f2dc9730455bd6c6c3ee0d591688933b45133642922717ee10b8ab132d6804。
- Debian 13 x86_64、Python 3.12.14、SQLite 3.53.1、botocore 1.44.22、Playwright 1.65.3、Chromium 156.0.8078.79、sans は OpenAI Sans。Node 24.22.3、npm 11.19.1、Miniflare 4.20260730.0、workerd 1.20260730.1。既設venvとnode_modulesを再利用、pip check成功。ロック変更なし。クリーンインストールは今回未検証。
- 10c636d との試験差分で旧Python 392件相当（旧CBT 2条件は共通処理化）と worker.test.mjs 3件を維持。前任報告 cb011ba の400 / 13を当時の環境で再測定していない。今回は台帳1、CBT幅と選択の組合せ追加3、空バンク1、NodeのR2・所有者等・競合3を追加。署名ブリッジ2件、ブラウザ、個別再試験は加算しない。前任の過去のローカル状態や本番操作履歴全体は独立証明できない。
- 変更一覧は git diff --name-status db4410e HEAD。上表の修正に対応し mobile-fixture と test-runtime は画面・障害注入用。AGENTS.md の旧OCR次回指示のみ過去形にし、正式原本全文確認、S0〜S8、独立監査・安全義務とv4共通規律を維持。
- 操作はローカルと専用Gitブランチに限定。配備拒否の試験は通信禁止。リモート参照、差分、ワークフロー不在を確認。https://cbt.tshr-admin.com と他資産にはアクセスせず、空の本番バンク、非公開81問107欄は変更なし。実在庫の再計測、課金変更、実教材の公開は行っていない。

## 受入条件対応表

試験の略称は online/*.test.mjs と tests/test_*.py の各ファイル名に対応。

|条件|判定|実装と試験証拠|限界・後続確認|
|---|---|---|---|
|C01|合格|session_ledger.py の SessionProfile と contracts。年度期・根拠・規則・順序・時間・配点・選択・法令日、欠損/未照合/一致を session_ledger、contracts で検証|合成は公式照合数に含めない|
|C02|合格|schema2_release、contracts。A/C/D由来、元版・レシピ・ID・同型、4部品の権利と専門承認を contracts、schema2_release で検証|実A/Cは独立照合まで停止、実権利未確認|
|C03|合格|worker、plans の /api/plans と /api/start。要約、所有者、再送、直前再検査、版と順序の固定、解答非開示を plans、schema2_release で確認|最新台帳の供給が必要|
|C04|合格|plans、0002。問題・位置・同型の事前状態、露出と閲覧通知、未確認を plans、migration で検証|サイト外は不明|
|C05|合格|worker、plans。モード・科目・回・分野・小問・初見・選択・未答・対象外・時間を得点と同時確定。plans の期限切れ、競合提出、再送|活動時間は未計測|
|C06|合格|0002、plans。4種、依頼ID・所有者・重複・状態・理由・再試行・完成計画の契約を plans で検査|合成readyまで。キュー実行は範囲外|
|C07|合格|0002、worker。migration で旧答案・期限・再開・履歴・復旧・未計測を比較。plans で失効後の得点保持と再配信・復習拒否|実D1復旧未確認|
|C08|合格|theory-shape、personal-practice、worker。online_cbt の320/390/412px各B17/B18で計画、開始、保存、中断、再読込、再開、提出、結果・履歴。schema2_release の署名付き両B各100点。理論90分、表示18大問22欄、採点17大問20欄|Chromiumのみ。全年度への一律適用不可|
|C09|合格|contracts、schema2_release、plans。由来、権利不明、未承認、HOLD、失効、枠、配点、法令日、計画後失効、署名・鍵・合成混入を拒否|実鍵の保管と更新は別途|
|C10|合格|worker、plans、migration、online_cbt、browser。旧版継続と失効優先、所有者分離、履歴単一、旧経路、空バンク、オフラインHTML|実R2保持は未検証|
|C11|合格|上記最終実測。旧試験を含め全件成功|Android実機未検証|
|C12|合格|worker、deploy、contracts。ISOLATED=yes 限定、Schema 1以外の配備拒否、空カタログ回帰|本番の現況照会なし|

## 次回実行指示（工程2用）

TAKITAKIJUJU/denken3-mock-generator の job/v4-phase1-audit を取得し、実行基準 7f562747bb3c5317f2d47934abed4924d97a1c96 から監査完了HEADまで文書差分のみであることを確認。最新SHAを記録し専用開発ブランチで工程2を実装する。AGENTS.md、正式原本全文、v3.1・優先訂正、docs/design/v4-requirements.md、v4-phase1-progress.md、本監査の制約を引き継ぐ。

理論の監査済みオリジナル固定1回、制約付き可変編成、分野別演習、分析初版を接続する。A/Bは公式照合・権利・完全回または供給が揃う範囲のみ、C代表回を検証する。実承認・権利不足なら隔離合成のみで受入し不足を明記。公式時間・配点、手計算との一致、初見/再受験、320/390/412px、Android実機、オフライン、全回帰を検証し未実施は明示。小単位でcommit/push、最終SHA・実測・判定を台帳に保存。自己承認、教材や秘密の流出、本番操作、mainマージ、既存枝への直接push、課金変更、他資産操作は禁止。ログイン不要、空バンク、旧非公開資産、配備ガードを維持する。
