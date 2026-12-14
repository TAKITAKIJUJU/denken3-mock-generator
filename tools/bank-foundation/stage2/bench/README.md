# F10 / F11：編成の測定と供給不足の診断

**オフライン専用・非承認。** Node 24 の標準モジュールと Python 3.12（JSON 関数つき SQLite）。Web・R2・本番D1・利用者の履歴には接続しない。外部依存や有料処理はない。検査に合格しても教材を承認・公開しない。候補ID・設問・答案・実際の履歴を報告に載せない。

## 再現

リポジトリのルートから。既存モジュールと同じチェックアウトで実行する。新しい空の結果フォルダに出力し、証拠ファイルを上書きしない。

    B=tools/bank-foundation/bench
    O=online
    D=$(mktemp -d)
    BENCH_ONLINE="$O" node --test "$B/bench.test.mjs"
    python -B "$B/window-check.py" "$O" > "$D/window.json"
    node "$B/run.mjs" "$O" "$D/synthetic.json"

実データが使える私有環境のみ、次を追加。E は既存 multi-lib.mjs のディレクトリ、R は theory、power、law の承認済み各 pins.json と objects を収めた親、K は所有者用 catalog.sha256 と objects、L は旧調査の凍結 ledger.json、P は電力の正式補正済み台帳。staging の場合も必ずその版の O を使う。旧 pin や期限切れのものを未承認の差替で回避しない。

    E=tools/empirical
    # R K L P は非公開の正規データを指定。キーや回答を引数に渡さない。
    node "$B/inventory.mjs" "$O" "$E" "$R" "$K" "$L" "$P" "$D/inventory.json"
    node "$B/run.mjs" "$O" "$D/benchmark.json" "$E" "$R" "$K" "$L" "$P"
    node "$B/history-check.mjs" "$O" "$E" "$R" "$K" "$L" "$P" "$D/history-after.json" wired
    python -B "$B/summarize.py" "$D"

新しい科目パックへの更新時は inventory、run、history-check を新旧混在なしで再実行し、window を同じ版から作成して summarize。職掌別の不足一覧が必要なときだけ inventory の末尾に新規の非公開出力ファイルを追加してよい。行ごとの科目・配置・技能・区分・供給状態は Git、チャット、報告 ZIP に入れない。補正台帳、実候補パック、ローカル作業用 .private/ も同様。供給の優先は独立審査可能な枠に限り、既知の観測区分と未確定の許容集合は変更しない。

## 何を測ったか

- run.mjs は同じ形の入力と固定 seed 系列で、科目ごとに合成50/150/500問と実バンク、直近履歴0/1/最大4回を比較。合成には問題本体も有効な承認もない。旧 fixture の法令基準日は実教材に使わない。履歴はその系列内で生成したものだけ。V8のプロセス内 Profiler で実際の empirical-d.mjs の composeEmpiricalD、visit、prefer、proofMatches 関数入口を集計。外部待受なし、版の変更・計時による打切りなし。入口には葉・枝刈り・再探索を含み、CPU時間や最適性の証明ではない。
- benchmark.mjs の prepare / select / benchmark が比較窓口。各方式の入力指紋、状態、選択条件、ペア重複、系列中初出・履歴窓内初出・直前比較、負荷ラベルの集計を分離。シナリオ・位置別区分を同じ seed で比較。予算切れ・候補不成立は HOLD、無効入力・例外は ERROR、出力違反は FAIL。候補除去、全証拠欠落、ノード上限、無効入力、明示的代替を別途試験。得点計算・法令・正答そのものの新規監査ではない。
- 新しい分枝限定最適化・ビーム・事前編成・CP-SAT本体接続は UNSUPPORTED。既存の直近抑止探索と別物。目的値・上界は未測定なら null、最適証明なし。CP-SAT の小型 fixture と5状態の扱いは F03 を参照。実行可能と最適を混同せず、矛盾集合の最小性は主張しない。既存 demand.level と stages は申告値で、5段階校正・実測正答率・本人評価との対応は未検証。
- inventory.mjs は既存 context と enumerate による実承認済みの全成立構成を利用。位置ごとの候補は総数と同時制約後の実到達を分離。観測U、候補の採用、組合せの実効数を混同しない。理論の選択は表示18問と採点17問の2経路を区別。
- diversity.mjs はID、family、元設問、確認済み祖先で関係する表示位置数を双方から数え、多い方をペア重複とする。全ての整数上限で、全ペアがその上限以下となる最大構成集合を小規模グラフの彩色上界付き探索で診断。これは本番の抽選法ではない。128構成を超える場合は HOLD、50,000探索単位で打切りなら下界と上界のみ。さらに既存 enumerate にも1回50,000直積の上限があり、超過時は未実測として扱う。小規模180グラフを別法の全探索と照合。
- history-check.mjs は実承認候補をローカルで復元し、直前のみ・最大4回・buildEmpirical の同一入力結果を比較。初期の履歴未接続版を再現する時だけ dropped、観測のみは observe、通常は wired。旧版の FAIL は接続漏れの再現であり成功扱いしない。window-check.py は現物の読取 SQL を使い、所有者、科目、モード、厳密な14日境界、最大4件、科目抽出前の64件上限を架空 SQLite で確認。実機・Worker上の実呼出や利用者データの読取ではない。

## 最終基礎工事：単一fixtureの計測

既存MRV・制約検査を再利用する短い合成試験（理論50候補、32編成、直近4回）。

    node tools/bank-foundation/stage2/bench/quick-meter.mjs online /tmp/d-quick-new.json

入出力の指紋と制約版、seed、呼出回数、重複、候補不足・停止理由を記録する。単一Nodeプロセスの壁時計・CPU・RSSは目安で、プロファイリングを含む。最大RSSはLinuxでプロセス起動からの値、他OSではnull。Workers CPUの測定ではない。計時・RSS以外は再現チェックに使える。未接続の方式はNOT_RUN。採点・承認やアルゴリズムの優劣には使わない。
