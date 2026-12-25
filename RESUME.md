# Astra 専門開発・隔離チェックポイント

以下は過去の工程記録。現行v4の担当、対象ブランチ、非公開DriveへのSHA-256付きチェックポイントと再開手順は [AGENTS.md](AGENTS.md) に従う。

基準 9557de839fc04d1cafe0617aec8b789ff9026c09。work が既存のため専用枝 astra/specialist-20261219。安全点は各節の直前 SHA と本ファイルを含むコミット（git log -1 --format=%H -- RESUME.md）。公開・正式承認・本番投入なし。main、ペース枝、正式DB、本人履歴、共有、DNS変更なし。非公開入力・成果・個別解答は Git 外。

## E1a 境界（直前は基準）
- 起動・Day1・追補・先行・旧統合・C30固定資産・DBアーカイブ照合。私有コピーは ../launch、DB は immutable。venv で requirements.lock のハッシュ固定インストール、online で npm ci --ignore-scripts、W5 check_env 必須PASS。Python 3.12.14、mpmath 1.3.0、Node 24.22.3、Miniflare 4.20260730.0。IR入口は PYTHONPATH=tools/bank-foundation を指定。
- Day1入口3件のNode 9、Python 62 PASS。C30 reference_check 成功。別cloneでW3 READMEのbundle手順、旧8e32c9afの reproduce.py old で両経路の誤受理再現。0f72bd4c で kernel.sha256 一致、new は誤受理を拒否。display_controls.py の端点・特異・陰性対照、test_slice.py 26、isolated.test.mjs 3 PASS（合成、CLOUDFLARE_CF_FETCH_ENABLED=false）。
- W3 は固定版での区間検算に限定採用。旧版不採用。合成の選択肢・説明・承認は移植しない。S4再実行・開鍵なし。既往表示32/32、MNA23/27、IR桁範囲差4 HOLD、対象外21未実行。拡張の根拠なし。新規候補・承認・登録0。次は未知容量を補わず共振制約で解く専用族、表示検算、隔離登録。

## E1b 専用ソルバ（直前 dfb9d4d）
- tools/specialist/resonance.py は巻線抵抗を含む単相直列共振の逆算に限定。既存閉鎖IRの型・端子を検証し、複素MNAで共振制約を解く。容量は未知のまま。丸めはπ上下界の有理数で証明。端点試験で仮の桁不足を検出、整数平方根に修正。
- python -m pytest -q tools/specialist → 13 PASS。C30保存版の公式問題と解答を照合。私有 ../launch/pack に直列共振改変1、自作直列電流1を生成。検算・隔離登録・承認はまだ0。次は表示独立検算の凍結を待ち比較。改変は既存v2、自作はoriginal-practice-v1を使用。

## E1c 隔離受入（直前 9b499dd）
- tools/specialist/isolated.mjs は既存の registerStudy と privateRuntime を利用。独立担当の表示限定KVL検算を凍結後、作問側と照合し解説・図・全肢を査読。初回自作で既存数値肢順序HOLD。IDを維持して改版し、独立検算コードで再凍結・解説再査読。承認条件の変更なし。
- source ../launch/venv/bin/activate 後 (cd ../launch/pack && bash run.sh)。直列共振改変1・直列電流自作1は各候補1/検算査読1/新C隔離登録1/正式0。メモリ内テスト限定の用途証跡。古い承認での正答改変拒否、ゲスト拒否、出題と再開の秘匿・表示一致、保存、採点、復習、履歴、分析PASS。実機・正式用途・本番は未試験。追加D・年度一式0。
- 次は電力。2018/2021とも17枠にDB注意あり。2018は台帳あり、知識要再確認も1枠少ない。公式再取得403。保存版で照合できる枠から行い、未照合分はHOLD。

## E2 電力（直前 64f5ee0）
- tools/specialist/balanced.py は平衡三相の線間電圧、線電流、P/Q/VA、理想変圧器換算、負荷率、容量制約に限定。python -m pytest -q tools/specialist tests/test_c_mutation_line.py → 59 PASS（E1の13を含む）。
- 私有 batch/annual.py で対象6回の全101枠について識別子・版・出現・掲載枠・配点を照合。2018の紙面保存頁と公式キーの固定資料を参照。配電1件は実際の条件改変を実行。旧生成解説の1肢が専門査読でHOLD、計算操作を明記し表示凍結を維持して再査読PASS。既存版変更なし。年度別A素材1/17、未完成・現行公式再確認待ち。配電として新Cにも利用する同じ1件。
- 配電1・変電設備3（結線、効率、容量）は各1候補/1検算査読/1隔離C/正式0。変電設備3問は同じ3件で新Dの1組も隔離PASS。本人履歴なしでデータ不足→テスト専用10欄→4問不足→3問組→15点採点・分析を実APIで確認。異系列・異位置を保持。その他電力7分野は今回追加0。
- 私有 ../launch/pack/batch で REPO と PYTHONPATH を専用枝のルート、CLOUDFLARE_CF_FETCH_ENABLED=false として python annual.py、python lessons.py、node acceptance.mjs line ratio peak rating set。次は理論・法規の限定候補を隔離確認。

## E3 理論（直前 93dc1f4）
- 2023上／2022上／2020のDB要確認は5／6／7枠。2023上を選択。C30の保存版の公式問題・キーと追補ハッシュ一致。単相の別の問いに改変。年度別素材1/18、全体未成立。位相1候補/1検算査読/1隔離C/正式0。E1と合わせ理論3件。位置・原理重複を考慮し、D3組扱いなし。
- E2と同じ batch で python lessons.py、node acceptance.mjs phase。次は法規の個別根拠と受入。理論の未収録6分野への今回追加0。

## E4 法規（直前 a96d65f）
- 保存版の基準日・施行版・本則・附則・例外を照合。新作で当時版との改変比較なし。設問の限定条件に限り法令系1候補/1検算査読/1隔離C/正式0。batch で python basis.py、node acceptance.mjs duty。現行技術基準の数値やMETI解釈に依存しない。W4のMETI未確認119件はHOLD。法規2024下13枠未完成、B分割なし。
- 次は全8件のモバイル表示スモークと私有パック読戻し。各候補の用途承認・正式登録・本番はいずれも0。

## E5 初回供給 r1（コード安全点 80c9c601cbd5c395392aba2c3fa309c15972b18a）
- 専用枝の上記SHAから非公開の astra-specialist-20261216-r1.zip を作成。所有者のみ・非共有を確認、Drive読戻しがバイト一致。SHA256SUMS 40件一致。リンクは本人宛の報告のみ。教材・生成用レシピ・査読記録は Git 外。パック内 00_RESUME.md、summary.json、batch/matrix.json を参照。
- 合計8大問（電力4、理論3、法規1）。8件とも独立表示検算、全肢・解説査読、隔離新CのAPI受入、Chromium 156 幅390で選択・採点・復習・5肢根拠表示・図のはみ出し検査PASS。隔離新Dは電力のうち3件共用で1組。実機、正式承認、正式登録、本番は未実施。A完成0/3、Cの追加は4/22分野、D実証1/22分野。既存分と加算しない。
- 再開は git log -1 --format=%H -- RESUME.md で台帳の先端を確認。私有コピーで source ../venv/bin/activate、必要部分だけ再生。全工程再現時は bash run.sh、bash mobile.sh。W3固定カーネル・既存承認ポリシーを変更しない。
- 次は2018電力の未完成16枠、特に変電設備の紙面原典・全肢の照合と独立改変。保存版で未照合の原典と現行版差分はHOLD。続いて理論2023上の17枠、法規2024下13枠。電力の未収録5分野（変電設備を除く旧不足分）も優先。正式な用途承認・実機・本番は別判断。開始時の保護対象はすべて不変。

## 仕様上書き・Phase 1（再開点23e00fe）
旧E2の途中作業は別のローカル枝に保全。以降は追加課金なしのPython量産を優先。電力・理論の年度別改変と新作模試が先、法規作問とC/Dは後。手作業作問・多段分離・旧ZIP再読・センター再取得・mobile.shは実施しない。軽微な表記差は注記。公開Gitにはコードと本台帳のみ。data/は非公開Drive専用。main・本番・正式DB・本人履歴・ペースUI無変更、法規119保留、正式承認なし。
- python tools/specialist/build_past_exam_dataset.py ../launch/catalog.sqlite3 ../launch/e2/pdf
- Drive固定DBの読取専用コピー、オーム社22冊と公式3 ZIP（7科目回）を集約。掲載行は電力563、理論598、法規329、各1995〜2026年度。座標不明・重複含む。公式JSONは本文が画像で、DBと重ならない99枠は原画像とキーを保持、本文・肢・解説を推測せず対象外。coverage_summary、missing_or_flaggedで不足を管理。次は計算と知識の自動生成。

## Phase 2（直前 5f38841）
- python tools/specialist/check_engines.py。固定環境、追加課金や外部API不要。水力、三相線路、変圧器の3系統8形式。表示数値と入力の一致、独立Decimal計算、肢重複・境界HOLD、誤キー陰性対照。各24件、計192生成試験。シード違いは独立在庫数を意味しない。
- 電力の明示的な正誤選択だけを抽出。論点・類似文・同一原典を除外して混成。9分野501パーツ、正誤各54問の構造と元キー整合。原典由来の事実と文脈の完全な独立査読は未実施。次は本試験枠での候補編成。年度別・完全新作の正式認定とは別。

## Phase 3（直前 aa01d2b）
- python tools/specialist/generate_mock_batch.py --seed 20270101 --count 5 → 電力5回、計100欄。生成に外部API不要。新たに風力計算を追加。各90分、A14、B3各2欄、全20欄100点。解答付きと問題用を分離。変圧器・水力は連問の前値を厳密に照合。python -m pytest -q tools/specialist → 29 PASS（非公開パーツあり）。Phase 2検証も再通過。
- 非公開Driveの power-engine-r3.zip に data 全10ファイル、手引き、ハッシュ。公開Gitには含めない。5回は混成候補で、新A年度完全改変・新B完全新作の認定なし。同一回内の系列判定は計算種別・知識の論点語と元ID。回をまたぐ再利用あり。知識は元キーと構造のみ機械検証。難易度校正・意味の独立査読待ち。
- 次は公式画像の未転記と年期不明枠を補い、電力年度別の枠に同じ技能の改変器を割り当てる。理論はデータ化まで。既存の正式承認条件と保護対象を維持。

## 品質改訂1（直前 f4a047c6）
- python tools/specialist/generate_mock_batch.py --seed 20270101。電力5回、100欄、正答各20。数値50欄は昇順・単位・間隔・丸め・別式検算、Bは中間値を表示丸めせず共通条件から再計算。水力年間、汽力送電端、三相降下と力率補償、変圧器全日効率を追加。Bの後問には与件数値を再掲しない。
- 知識501から62除外、439パーツ。文字崩れ・主語・類似度は機械判定で、専門校正の代替にはしない。check_engines.py の回帰192計算・102知識、python -m pytest -q tools/specialist 32 PASS。次は理論6系統。

## 品質改訂2（直前641423c）
- python -m tools.specialist.generators.theory.audit ../launch/check/experiments/rlc/mna.py。6系統21形式を各10件、210大問290欄の別式照合PASS。直列交流はさらに固定W3の独立プロセス10件、共振は既存の複素MNAを使用。値の確定しない境界はHOLD。
- 理論598掲載行から単独命題候補30件を抽出して査読待ち。電力型の正誤注釈がないので、9分野の原典キーワードに対応付けた規則から108パーツを別生成。原文の直接抽出とは区別。9分野各20問、計180件でキー・根拠・論点・異なる参照元を照合。原典から個別に真偽を証明したものではない。次は選択式Bの採点を含む統合。

## 品質改訂3（直前7cafb57）
- 専用枝のルートで source ../launch/venv/bin/activate。python tools/specialist/validate_release.py ../launch/check/experiments/rlc/mna.py ../launch/power-theory-r4.zip で非公開の過去問データから一括生成・検算。模試だけの再現は python tools/specialist/generate_mock_batch.py --subject both --seed 20270101 --count 5。
- 電力5回100欄、理論5回110掲載欄。数値は50+90欄を別式照合、理論の直列交流はW3でも照合。正答各20/22。理論は問17・18いずれの採点経路でも100点、選ばない方を除外。系列は同一回で重複なし（論点タグと計算形式基準、回をまたぐ再使用あり）。python -m pytest -q tools/specialist 33 PASS。
- 非公開Drive power-theory-r4.zip 所有者のみ。読戻し同一、15ファイルのハッシュとZIP検査PASS。SHA256 6f2f1bd22c17db5d47fde37fe924422fcf501a43940f97d88b81e20f472adada。
- 計算は表示値を別式に代入し境界を保留する限定モデル。知識は出典・規則との整合検証。公式難易度、文章と誤答の教育的妥当性、正式な年度別／完全新作認定は未確定。次は専門校正後に隔離CBT登録、ブラウザで保存・再開・選択採点・復習・分析、AQUOS R6 Brave実機、本人の用途承認と別途本番許可。保護対象変更なし。

## r5 Phase 1（直前bb3000ac）
4桁有効数字・末尾ゼロ省略・昇順・近接拒否を共通化。丸め境界は保留。結果と単位を解説末尾で検査し後問に丸め前代入を明記、定石補足と知識パーツ語調正規化を追加。validate_release.py を作業用出力で回帰、専門テスト35件。次は構造分析と追加計算器。旧版の上書き・外部公開なし。

## r5 Phase 2
22c1379 の続き。patterns.py は非公開の3科目索引・理論詳細・S4校正CSVから設計候補528件（法規143、うちB33）を生成。原文・数値を転記せず、適用モデルは仮説。原本は個別版で予想2のBをOCR、予想1と対策2冊は抽出テキストを部分参照。模擬問題集は全文取得不可で理論抜粋と索引を使用。原本全件照合済みとは扱わない。法規119 HOLD継続。compound.py は各6形式、各50組の両小問を別式で検算。専門テスト47件通過。次はA/B分離編成。データ公開不可。

## r5 Phase 3
cf51009 の続き。非公開の power-theory-r5.zip をDriveで読戻し、所有者のみ、全バイト・内部34ファイルのSHA-256一致。ZIPのSHA-256 3b144d1d5bb11fc2dcf7cbcfbb54141a61947ea672d7b89b22accc7a59e112df。
再開は非公開作業域でパックのdata/を復元し、patterns/をdata/patterns/へ置く。python -m tools.specialist.release5 出力先.zip で同じシードから再生成。python -m pytest -q tools/specialist は51件通過。
Aは電力2023上・2021・2020、理論2023上・2022下・2022上。元設問の構成を参照した候補で、式導出は計算扱い。電力2023上問8は重複索引のうち変電設備を仮採用し未確定。Bは各回新規6形式を搭載。12回210大問252欄、計算164欄と知識88欄を検査。選択別の得点と正答分布を再検査。非公開の設計候補は原本全件の校正未了。次回は年度重複照合、法規の個別条項裏付け、難易度・誤答校正、隔離CBT・実機試験、本人承認。正式登録なし。保護対象変更なし。

## R5b 年度監査（32d519aから）
既存R5を保持。python -m tools.specialist.revise_r5 入力R5.zip 保管済み20230820_ch_third_a01.pdf 出力R5b.zip で再現。正答表のSHAを既存証跡と照合し本人確認とも一致。電力2023上問8は配電を採用。重複は当該座標だけ除外。既存の機材組合せを転用し、問11の重複論点1肢を既存の検証済み正命題と交換。新規作問なし。全6回の分野105/105、形式104/105。式導出は計算、定性的な大小・波形判定は知識。理論2022下問2のみ知識に対して計算。既存の静電気問題を流用すると問6と論点が重なるので保持。
非公開Drive power-theory-r5b.zip 所有者のみ、読戻し一致 SHA256 2c350433a9c643cc5852055933b38efa140af7e39c5ebdccbe4a54c0834646d6。今後の不明点は公開情報の事実照合可。センター直取得と転載は不可。次は既存オフラインCBTで12回の統合試験とmobile.sh、実機準備。

## R5b 隔離CBT（da107c5から）
CloudはSSHのみ。既存Courseとoffline_pageを使用。非公開作業域で python -m tools.specialist.r5_cbt 入力R5b.zip R5b-CBT.html、python -m tools.specialist.r5_mobile 入力R5b.zip R5b-CBT.html。実データ・テンプレート・本番登録・正式DBは変更しない。元の受験履歴と位置保存を両方隔離。配布版に採点情報を同梱するためソース解析への秘匿性はない。提出前の表示・保存履歴には正答を出さない。
旧統合 mobile.sh を私有pack内で1回実施（8ケース通過）。別途、R5b HTMLは管理下Chromiumのfile直開き制限によりPlaywrightで同じバイト列をオフラインのテスト用originに供給。360×800、12回18経路、100点と誤答95点、MathML・再開・解説復習・選択採点・保存分離PASS。専門テスト51件通過。非公開Drive R5b-CBT.html 所有者のみ、読戻し一致 SHA256 0108620312cb5fa35d0e77e448c6b08e2c73c3c96ffe6bd7bca16763e6b8d5dc。AQUOS R6 Braveでローカル起動・保存再開・横向き表示・選択採点は本人実機で未確認。法規119件HOLD維持、正式承認・本番反映なし。

## R5c 表示改訂（8863316から）
入力は非公開R5bのまま。python -m tools.specialist.r5_cbt power-theory-r5b.zip R5c-CBT.html で生成し r5_mobile に同じ2引数を渡す。条件表122大問、SVG40大問。直列共振は未収録で描画関数のXMLのみ確認。Pace 5e8c9e6bの配色・選択肢・ヘッダー・タイマー・解答進捗を既存CBT向けに部分移植。f10c6c84のMathML行保持を適用。別アプリの全画面遷移は移植せず。R5bとの採点データ・解説・選択肢・配点一致。履歴はr5c専用。専門51件、mobile.sh一回8件、360px全12回18経路と95点ケース通過。Brave実機は未確認。非公開Drive R5c-CBT.html 読戻し・所有者のみ確認、SHA256 58179dc40c278e06585b35a0164d08a13bc7693d05b9620e72bf946c780275b8。正式登録なし。

## R5d 実機指摘の表示修正（a555705から）
R5b固定入力。r5_cbt と r5_mobile に入力ZIPとR5d-CBT.htmlを指定。122条件表撤去、旧40図の不足条件を本文に残し62図追加、図102・文章20。定数9件を指数表記。ラジオの操作を維持し視覚上の丸を一本化、ヘッダー内メニュー・下余白修正。Pace画面遷移は移植せず。R5b採点情報・解説・点・選択肢一致。専門51、mobile.sh 8、Chromium 360px全18経路と95点、SVG文字境界検査通過。非公開Drive R5d-CBT.html 所有者のみ・読戻し一致 SHA256 0c8d1fa0562f6b40c06408b75729c45c5ac7c5b81e35cab3fd9c0ed6e81ff329。AQUOS実機再確認待ち。正式反映なし。

## R5e（4765e9aから）
R5b固定入力、r5_cbt と r5_mobile の出力／検証対象を R5e-CBT.html に変更。A本文統合、図102件に既存拡大操作、三角形寸法表示、理論18/18・選択後20/20の動的上限。故にの一括置換廃止。既存選択肢3か所を復元し9数値は等価な指数表記。全210問のビルドLint違反0。R5dと正答・点・解説一致、他の選択肢差分なし。専門58、mobile.sh 8、360px全18経路・95点・SVG文字境界通過。Drive所有者のみ、読戻し一致 SHA256 9e8605c192844bb29701c551384894ca7e9ed9725f6c405c68902ad0dbc0687e。実機再確認待ち。正式反映なし。

## R5f 解説パイロット（3087445から）
電力年度別A第1回のみ17大問20枠に採点後の2タブを追加。非公開DriveのR5f-CBT.htmlを第3引数にして python -m tools.specialist.r5_cbt power-theory-r5b.zip rebuilt.html R5f-CBT.html で同一バイト再構築可。教材・タブ本文はGit禁止。第三引数なしはR5e。所有者のみ・読戻し一致、SHA256 3e289fc5a21183e74fbc7d098464710469364367fb81d1ec69570b3029cb90a0。
計算9枠は途中式をPythonで評価し既存の独立検算値と照合、知識11枠は全肢根拠と判定照合。日本語Lint違反0。R5eと全設問、配点、選択肢、正答、既存解説一致。他11回packed同一。専門64、mobile.sh 8、360px全18経路と95点・タブ切替通過。R5f履歴分離。実機確認待ち。正式承認・本番反映なし。

## R5g 参照HTMLに合わせた解説構造化（b318da0から）
理論306・電力153のHTML内の圧縮データで見出しを確認。法規HTMLは転送上限超過のため本人提供のchoice_reason・combatスキーマと抜粋を参照。電力年度別A第1回20枠のみ。理解3段・攻略4段、手順番号、条件・省略・類題応用を分離。既存の途中式・補足維持。python -m tools.specialist.r5_cbt power-theory-r5b.zip rebuilt.html R5g-CBT.html で同一バイト再構築済み。教材・参照HTML非公開。Drive R5g-CBT.html 所有者のみ読戻し一致 SHA256 d6d70821bed45763c3701a4e206e1ee34af77d9ecd7e8880b8d63a3b4c9b9ff8。
独立計算9枠、知識11枠55肢、Lint違反0、専門65、mobile.sh 8、360px全18採点経路と95点・タブ切替・他11回フォールバックPASS。実機確認待ち。法規119件HOLD、本番変更なし。

## R5g2 結論・肢別根拠の修正
前回の検証では採点キーと根拠を確認したが結論の丸数字照合が不足。構造化知識枠はcorrectから結論を構築し、独立したUnicode照合と接頭辞Lintを追加。R5gを第3引数に再構築。11問の結論、3問11肢の接頭辞を修正。他11回と残る教材データ一致。専門75件、360px対象回20枠の採点・タブ切替PASS。非公開Drive R5g2-CBT.html 所有者のみ読戻し一致 SHA256 e63c7cbb1cca985c9dfe002dfb2c9f088e2481af673130d8384721d9e09371ed。保護対象変更なし。

## 本番CBT本体・初期出題0件（38ac748から）
R5g2で隔離HTML終了。他11回への展開なし。本番デプロイ・公開承認・本番DB操作なし。履歴・承認・ベンチマーク・法規119件HOLDを維持。
- 本番候補はリポジトリ直下から `npm --prefix online run build -- --output /tmp/cbt-modules.json`（Python環境、PlaywrightとChromium、onlineのnpm ciが必要。出力先はリポジトリ外の新規JSON）。旧deployスクリプトは使わない。既存の本人・ゲスト分離を使い、既定は双方0件。過去の受験は履歴から開く。ゲストには本人用の供給を許可しない。
- 3科目・4モード。年度範囲は登録済み最新年度から15/31年、未投入時は日本の当年度から。将来の本人用固定版は非公開の --manifest で指定。tools/production_cbt.py の検証と online/publication.mjs のカタログ・配点・期限照合を通し、正答とタブは採点後のみ返す。法規は条文根拠・基準日・現行確認・確認期限が必須。現行性の審査は別工程。実教材、非公開マニフェスト、ビルド出力はGit対象外。
- ローカル回帰はPython 1196件（初回1186通過、テンプレート更新中の旧引数5件とbotocore不足5件は対象35件の再試験で解消）＋本体新規7件、別ツール42件、Node既存137件＋本体5件。360px Chromiumで12通り、年度境界、独立2タブ。Miniflareの合成データで理論2経路・電力・法規の保存再開、採点、採点前の非露出と復習を確認。
- 次は本番の現行モジュール・設定・バインディングと切戻し版を照合し、承認後に空のWorkerのみ段階反映。本人/ゲストの空一覧、旧履歴、AQUOS R6 Braveを確認。教材の審査・登録は別。

## 本人用過去問先行公開
Worker fe7e1b44-64f1-4797-9c12-21ebda46046c 100%。直前の0件版 03ba8b38-da6a-46de-a568-20eca7301bd0。接続18件維持。本人専用の過去問そのままに電力・理論2025下期、2026上期のみ。全70大問84表示欄で公式正答・binding照合、実Worker読戻し84欄、ゲスト0件。本人実ログインは未確認。ローカル公式再構成で4回の採点・既存解説と360px開始、公式チェック・ビルド24+6通過。
Driveの550件と画像索引・法規SVGを検証。対象4回に一致する解説なし。R7の期不明電力問12も正答不一致で流用禁止。非公開作業先は ../launch/import。node online/past-launch.mjs で現行R2棚卸しactive.jsonと公式原本を照合、tools/past_launch.pyでDrive照合後、launch.jsonを本体ビルドに指定。現状は一致するリッチ解説があれば停止。残り2012〜2025上期は原典画像・正答表の確保と照合、対応する既存HTML/MathML/SVGと法規構造化データの安全な取込が必要。法規は現行性未確認、119件HOLD維持。

## 恒久ルール（本人専用CBT、従来の競合する停止条件を更新）
- 本人認証限定。ゲスト・公開Gitに教材を出さない。履歴、承認記録、保護対象、法規119件HOLDを保全。
- 過去問DB、本人提供のDrive資料を正規入力とする。15年・31年・参考書構造の個人利用に公式PDFの全件照合や商用クリアランスを必須としない。出所・未照合を表示し、正答不一致を保留。過去問を分野別演習に混ぜない。
- 法規は計算・照合済み分から段階投入。未照合は「現行法令未確認（改正注意）」を表示し、現行確認済みと扱わない。他科目は独立進行。
- 改変・新作の個人用投入基準はSymPy独立検算、正答一意性、丸数字・重複接頭辞Lint、360px表示確認。Z3、Lcapy、NetworkX、OR-Tools、ミューテーション試験は任意。
- UI・DB構造の大改修は本番前で停止。通常の教材投入は自動試験全通過と保全確認後、同一ターンで本番反映まで進める。

## 15年度・本人用過去問反映済み
Worker 309b3519-6249-49f1-9852-32919cff1d0f 100%、直前 fe7e1b44-64f1-4797-9c12-21ebda46046c。18 binding維持、本人用R2の53版をSHA-256照合、既存4版と合わせ57回。ゲスト実API 0。新規過去問は分野別演習から独立。既存D1・承認台帳・原典の変更なし。旧版へ切り戻すとこの53版の受験は一時的に再開できないので、次版も既受験の版ハッシュを保持すること。
- 非公開作業先 ../launch/import。tools/owner_past.py の入力は同ディレクトリ、../launch/e2/pdf、../launch/supply_delta/supply/law_links.jsonl。I参照119 IDを照合し、対象期間の110座標（公式版との重複5含む）除外。配信は最終papers.jsonのハッシュだけ。検証中の旧スナップショット・転送断片は配信対象外。法規の警告を維持。DB未収録・除外のある回は収録分配点。
- 電力308、理論330、法規126。両タブ全小問308大問、理論2大問は片方の小問のみ、全欄フォールバック454大問。正答不一致1大問ほかの除外一覧は非公開Drive。法規のdata-m参照239箇所は式本体がなく未収録表示。数式辞書を入手して対応。新規解説生成なし。
- ビルド24+7、関連Worker16、ローカルMiniflare実教材57版・360px全57回の開始と424欄のタブ検査通過。本人ログイン後の本番実機は未確認。教材・明細・実教材試験は非公開領域のみ。

## 法規数式復元
本番 fe7a352b-2239-4590-8f8f-49b2dc023ca7 100%。既存版のハッシュ・履歴・119件HOLD維持。非公開の ../launch/import にて law_rendered_math.json.gz 1862件の展開SHA照合。python tools/law_math.py ../launch/import で旧papers.jsonからresolved.jsonを作り、後者をビルドに指定する。旧版の再ビルドでパッチを落とさないこと。新規生成分は直接辞書参照。239参照すべて解決、実配信版の239件読戻し確認、ゲスト0。ローカル360px 57回、424欄切替、法規MathML 939要素、丸数字と接頭辞Lint、回帰24+8 PASS。

## 全31年 1996〜2026年度
本番 26e52e09-669e-4694-8827-aa233c92c3e8 100%、直前 fe7a352b-2239-4590-8f8f-49b2dc023ca7。本人用104回1290問。旧57回はresolved.jsonのまま固定。tools/owner_past.py の従来3引数に --extend31 を追加し all31.json を本体ビルドへ渡す。47版追加。2002年度以前は1欄5点の演習配点、小問数は実データ。法規2003年度はHOLDのみ。旧法規の追加参照1372箇所を非公開R2のSHA固定辞書で補完。旧239参照も維持。
電力539、理論579、法規172。2タブ全欄576大問、理論3大問は一部。保留150座標（119原典のHOLD延べ141を含む）。別に範囲外・年不明28、期不明19、重複3行。Driveに対象外一覧。ビルド24+10、ローカル104回（レート制限後4回別実行）、旧法規7回時間再検査、360px全年度指定・767欄切替・未解決0。本番版104回読戻し・実URLゲスト切替確認、本人実機未確認。私有ファイルはGit外。

## 12/18 パッチ回帰チェックポイント
22eed18 に v4_1218_ready.patch 適用。過去問の採点応答は正答・本人選択・answerOnly のみ。採点前は従来通り非開示。元データ不変。法規固定教材は公開Gitに含めず、Driveの denken3_v4_1218_codex_patch_20261217.zip を data/private_1218.zip としてローカル配置。参照v2.4は data/private_v24/ に展開（いずれもGit対象外）。専門97、Node全体、Miniflare実104回保存再開・採点・履歴、360px 104回1490採点枠通過。次は代表3問のみ、本番は解説OFFのみ反映。

## 12/18 本番反映・12/19再開
- 44582d2 を先行push後、代表3問のみ非公開ドライラン。validate_slot / validate_all_topics_parity、360px両タブ、v2.4 strict G01–G13 全通過。小数の番号誤検出対策は物理量記号付き表示。量産・新問公開なし。
- 本番 denken3-cbt 2cd4dd67-b199-4ef9-ba85-c1db3879085e 100%。切戻し先 26e52e09-669e-4694-8827-aa233c92c3e8。18 bindings同一、104回1290問、ゲスト0件。D1/R2書換えなし。Node147、専門97、法規119 HOLD維持。
- 12/19 は非公開ZIPを上記配置し、リポジトリ直下で次を実行。公開Gitへの参照資産・ドライラン結果の追加禁止。
```sh
source ../launch/venv/bin/activate
export P="$(cd ../launch && pwd)" PYTHONPATH="$PWD"
(cd data/private_v24 && python3 verify_bundle.py)
python3 -m pytest -q tools/specialist
python3 "$P/test3.py" && python3 data/private_v24/scripts/validate_v4_explanations.py "$P/dryrun.json" --strict
```
- 最終行は同じ非公開作業環境の three.json を再検査。量産は data/private_v24/02_CODEX_PROMPT_1219_MASS_PROD.md を参照し電力から。tools.specialist.reference_v24.Reference("data/private_v24") の routes と records で対応を確認、audit に表示後の両パネルHTMLを渡し strict を実行。法規は unverified_law と改正注意を維持。過去問そのままへの解説再付与禁止。

## 過去問一覧の年度順
3科目の過去問一覧を年度降順に変更。同年度内の順序と受験時のコース番号を維持。360px回帰を含む7件PASS。本番 ad1e56c7-f38e-4d26-8dca-e1c11a3083ad、切戻し先 bc34de25-2c0c-4f02-bca5-a64724d582ce。

## 過去問一覧の対象期間
対象期間の切替を廃止。3科目とも収録全年度を年度降順に表示し、実在する収録年度だけを指定可能にした。360pxを含む回帰7件PASS。本番 6526e2af-86fc-4c7f-8379-e7c0dee252c6。切戻し先 ad1e56c7-f38e-4d26-8dca-e1c11a3083ad。オフラインHTMLは非公開Driveに保存し、所有者のみ・MD5一致を確認。

## 360pxレビュー修正
年度・期の降順、各回の区切りと開始ラベル、2列の出題形式、年度解除、最終問の終了確認、ヘッダーメニュー、選択B案内、問1からの答え合わせ、解説非表示の案内を反映。専門・本体回帰104件、Node公開経路10件、実教材HTMLの360px受験・採点3科目を確認。本番デプロイ前。更新版は ../shared/CBT-Past-Exams-31.html（104回、1290大問）。オフラインの保存キーを維持。

## 法規の現行法レビューを取り込む隔離オプション
基準 445e0c75425c94e19b49ca42266ee23c02ccb82c。通常実行は従来どおり119原典をMETI理由で保留。新しい `--law-review-zip` を明示したときのみ、検証済みの隔離差分ZIPを固定SHA・原典ID・版・原典ハッシュで検証し、RELEASE 117原典のみMETI理由の保留をスキップする。除外1／法規HOLD1／解説HOLD5、重複・不一致など別理由の保留は維持。公開Gitにレビュー明細・教材・非公開ZIPは入れない。

Codexの非公開元環境で、元入力の作業コピーを用意し、リポジトリ直下から以下を順に実行する。引数は元作業の入力と検証済みZIPへのパス。後段は前段が出力した `papers-reviewed.json` を読む。レビュー版の数式は取り込み中に解決するので、旧57回専用の239参照復元コマンドでこの出力を加工しない。

```sh
python3 -B -m unittest discover -s tests -p test_owner_past_law_review.py -v
python3 -m tools.owner_past "$IMPORT_WORK" "$ORIGINAL_PDF" "$LAW_LINKS" --law-review-zip "$REVIEW_ZIP"
python3 -m tools.owner_past "$IMPORT_WORK" "$ORIGINAL_PDF" "$LAW_LINKS" --law-review-zip "$REVIEW_ZIP" --extend31
```

候補は `all31-reviewed.json`。両範囲の `holds-reviewed.json`／`holds31extra-reviewed.json`、版・配点・表示・解説・開始済み受験の互換性を検査すること。117は原典ID数で、採用大問数ではない。レビューは現行法の範囲で、受験基準日への適合・公開承認・本番配信は意味しない。既存の法規注意表示も維持。モック回帰と実ZIP／原典対応表の照合まで実施し、実教材の再生成と配信は未実施。

## 法規候補への切替準備：旧受験の互換
隔離の次期一覧105回と、切替直前の旧Workerから採取した archive 付き旧版100回を分けて渡す。旧版自体は書き換えず、明示した旧索引から再開専用版を選ぶ。現役と同じ版は重複登録せず、索引の年度・期・科目を固定し、追加枠に未使用番号を割り当てる。旧版は新規一覧・新規開始の対象外。開始済みの同一要求の再試行、途中再開、提出後の答え合わせは、本人所有の凍結プランにある catalog・archive・問題位置を使用する。別セッションの受験は開かない。

```sh
python3 -m tools.production_cbt --manifest "$CANDIDATE/all31-reviewed.json" \
  --resume-manifest "$PRIVATE_COMPAT/live-old-archives.json" --output "$STAGING/worker-modules.json"
python3 -B -m unittest discover -s tests -p 'test_past_archive_compat.py' -v
DENKEN_PAST_COMPAT_FIXTURE="$PRIVATE_FIXTURE" node --test online/past-archive-compat.test.mjs
```

オプションの実データ試験は、私有環境に `compat-active.json`、`compat-resume.json`、`live-old-archives.json`、`live-bank.json`、`frozen-live/<SHA>.gz`、`import/owner/<SHA>.gz`、`runtime-law-math.gz` を配置した時だけ実行。コミット対象外。次回切替時は直前の本番バージョンと索引を改めて照合し、それまでの再開専用版も失効の承認がない限り保持すること。旧版R2を削除・上書きしない。ここでは本番D1/R2/Workerへの書き込み、正式切替、Android実機操作は行っていない。

## CP37 教材品質一括改善・本番100%反映（基準 CP36 `63277e783372d4f5005dc4de801d8c111be43c85`）
- オーナー明示承認に基づき、Gemini統合品質監査v2.1（全1,479問: S=18/A=132/B=126/PASS=1,203）の修正パッチ適用・未修正S図版13問のベクターSVG清書・共通CSS/JS改善・通常文字純黒化（`#000000`）・オフライン教材`presentationPin`版管理を本番100%反映済み。
- 本番反映: Worker Version `2868b881-a9ac-40a9-bbfb-f12dbd52cdfd`（Deployment `6d6e4af4-760b-406b-ab28-bdfc95a7d754`, 100%）、Presentation Pin `eaf220a038cb5517ebba4832f27768aed9821bd4e983410ede68669d7b551242`（R2 44シャード更新・旧版非破壊保全）、23 bindings維持。切戻し先: CP36 `c6f2a0f8-0fd8-4992-aa66-80916068ddba`（旧Presentation Pin `57cd2c52faaba9da8a08775003defc08de7479df70b221a51824a7f37109c911`）。
- 改善結果: S 18/18修正（残0）、A 118/132修正（データ113+共通CSS/JS 5、残14）、B 68/126修正（データ14+共通CSS/JS 54、残58）。検証: Node回帰43/43 PASS、Python CBT 8/8 PASS、Chromium 360×780白背景確認PASS、本番スモーク16/16 PASS、D1履歴読取確認（30行不変: 共有14・分離16、改変・削除なし）。
- 未完了項目の維持: 正式STEP5B完了、Codex独立監査、Dot再統合、Android実機確認、既知Python環境HOLD5件、分離履歴のオーナー実機救済はいずれも未完了のまま維持。



## CP38 最新本番（2026-12-26 JST）
- Worker 5683f4a1-52cd-427d-9dbd-07beb3be6f0b 100%、deployment d9b14f4b-6f89-4025-8836-d0aab3581940、実コード eee8abb5626c8e624c4dd9d5dd11a5b791d1f171、切戻し AG CP37 2868b881-a9ac-40a9-bbfb-f12dbd52cdfd。
- AG CP37新presentation pin eaf220a038cb5517ebba4832f27768aed9821bd4e983410ede68669d7b551242・44/44 shard SHA、23 bindings・250ms runtime・28 module実一致。D1 3DB 事前事後完全一致、R2書込み0。CP34/35/36保全、オフライン受験/取得は廃止（旧未同期のみ救済）。
- 過去問専用成績分析・折畳ホーム・受験/設問CSV、Node31 PASS/1SKIP、Python25 PASS、Chromium 360/393/412 ダッシュボード15/15・同期6/6・退役4/4、本番未認証19スモーク合格。実Android・正式STEP5B・独立承認・Python既知環境HOLD5・旧履歴統合は未完了。
- 非公開最終ZIP https://drive.google.com/file/d/1_CbbYEtYzRyDQ1-lWm3ddnEHfhe1GBlx/view SHA-256 23bf17048b3ab2f3a764646f4991d73e8a311809b33fdcf59367b24f6c353bcd 読戻し完全一致。事前/事後暗号化バックアップ・実画面・検証・CSV定義・復旧手順同梱。
- 次作業はCP38専用枝最新HEAD起点。AG CP37・オンライン専用・既存画面と成績集計を消失させない。未承認候補の混入禁止。
