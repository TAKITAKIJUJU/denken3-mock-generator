# Wave 0 知識基盤の実装・受入記録

検証日は2026-12-10 UTC（2026-12-11 JST）。引き継ぎ点は
`65d7bad06b0f2063baaa03f9e5e12ebb79fcd5ab`。
AGENTS.md、正式原本v3.0（A1〜A8、D1〜D7を含む）、v3.1補足仕様、
次期開発計画とR2運用記録の適用順に従った。
知識基盤の既定実行経路は `python -m denken3.knowledge`。

## データと処理経路

| 機能 | 実装と検証範囲 |
|---|---|
| Knowledge Store | Pydanticで数値規則、属性比較、因果、条件付き法規範を識別する。原子は安定ID・revision、著者と由来、単位付き変数、適用条件、例外、根拠箇所、有効期間、必要な別の知識原子を持つ。原典参照は文書ID・revision・入力SHA-256を必須にし、必要に応じて問題ID・revision・内容SHA-256を固定する。AI分析は `pending` のまま扱い、独立確認は根拠付きの著者版への審査として記録する。 |
| Legal Registry | e-Gov v2 JSONと省庁PDF・HTMLを別の取得経路として保持する。資料バイト列のSHA-256、URL、取得日、法令ID・公式版ID、原制定・改正版の公布日、施行日、適用期間、条・項・号、経過措置、条件・例外、出題日と法令基準日を保持する。適用期間は開始日を含み終了日を含まない。基準日で版を評価する。経過措置が当たる場合は通常規則を保留する。e-Govの取得時点の現行版は施行日から取得日までを観測範囲とし、適用条件・例外は確認待ちから始める。省庁PDF・HTMLの条文情報は資料ハッシュに結びつけて編集者が登録できる。 |
| Logic Verifier | 強Kleene K3を真条件・偽条件の対でSMTに変換する。型付きASTはブール、同一単位の厳密有理数比較、線形式、否定、論理積・和を扱う。前提が充足可能かを先に確認し、命題の必然・偽、未確定、矛盾、時間切れ、資源上限、ソルバ未対応を区別する。反例があればモデルを返す。未指定の変数はモデル上で変動し、明示UNKNOWNはK3で伝播する。モデル検証と専門確認の状態を別々に返す。 |
| Lineage Tracker | SQLiteの `records`、`heads`、`dependencies`、`events` と `certifications` を使用する。根拠・法令 → 知識 → レシピ → 問題に加え、テンプレート・検証器を追跡する。参照は版付きで、外部キー、現行版チェック、再帰CTEによる安定IDの循環検査を通す。改版・取り消しは依存先の状態と認定を同一トランザクションで失効させ、理由、時刻、旧版・新版を履歴に残す。新規利用時にも有効期間・版・原典参照・実行コードの指紋を読み直す。過去の固定模試ファイルは書き換えない。 |
| Recipe Registry | 既存の `rl-loop` と `series-parallel` を版付きで登録できる。入力単位と制約、禁止条件、知識・テンプレート・検証器の版を固定する。問題生成は既存 `build_numeric` と独立MNA等を呼ぶ `verify` を再利用し、入力・図・解説・採点ルールのハッシュを問題へ結びつける。Tier 0/1/2の認定、監査証跡、有効期間と個別取り消しを保存する。問題の承認には知識・法令の専門確認と、問題・図に結びついた独立解答、解説・採点の確認証跡が必要。認定から承認への自動遷移はない。Wave 0の承認は知識DB内の記録で、既存の本番バンクや固定模試配信への昇格は行わない。 |

`tests/test_knowledge.py::test_real_generation_audit_boundary_and_propagation` で自作の根拠資料を起点に、
知識・適用条件・例外 → 既存直流レシピ → 実SMT・独立検算 → 監査待ち → 根拠改版による
知識・レシピ・認定・問題の失効まで実行した。別の隔離fixtureで独立解答のハッシュ不一致、
専門確認欠落、認定だけでの承認を拒否し、正しく紐づく模擬監査の記録と検証器の取り消しによる失効を確認した。
これらのfixtureに教材の問題本文・正答は含まれない。

## 実行・再現

Linux x86_64、Python 3.12.14、SQLite 3.53.1、Chromium 156.0.8078.79で確認。
私有データを置く場合はGit管理外の `.catalog-data/` を使用する。
原典DBは復元済みスナップショットを読み取り専用で参照する。DB側の書き戻し、改版、
R2からの再取得または再保存を今回の処理に含めていない。

```bash
umask 077
bash setup-phase0.sh
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-r2.lock
.venv/bin/python -m pip check
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a

mkdir -p .catalog-data/wave0
.venv/bin/python -m denken3.knowledge --db .catalog-data/wave0/knowledge.sqlite3 init
.venv/bin/python -m denken3.knowledge --db .catalog-data/wave0/knowledge.sqlite3 implementations
.venv/bin/python -m denken3.knowledge --db .catalog-data/wave0/knowledge.sqlite3 --help
```

`evidence`、`egov` / `legal`、`atom`、`artifact`、`recipe` の順に根拠と版を登録できる。
型付きJSONの例は [統合テスト](../../tests/test_knowledge.py) を参照する。
`implementations` は現在のコード指紋を出力する。`evaluate` と `generate` に対象日を渡し、
法規では出題日・法令基準日のJSONも渡す。生成した問題オブジェクトはPythonの `Registry.generate`
で受け取れる。CLIは検証結果とハッシュを出力する。`review`、`certify`、`get`、`history`、
`impact`、`revoke` で審査・履歴・影響範囲を操作する。原典参照の登録や利用では
`--catalog <復元済みのcatalog.sqlite3>` を指定する。

## 公式資料と原典参照の実測

| 対象 | 結果 |
|---|---|
| e-Gov v2 / 電気事業法 | HTTP 200、JSON 1,289,653バイト。SHA-256 `497f26cb05b9e5dea2588d2898acd3d6d7e49bbd8fae4ba348e10fc6cfdd27b9`。版 `339AC0000000170_20261202_508AC0000000068` の本則第1条をCLIで登録した。原制定公布1964-07-11、該当改正版の公布2026-07-24、施行2026-12-02。適用条件・例外・専門判断は `pending`。 [取得エンドポイント](https://laws.e-gov.go.jp/api/2/law_data/339AC0000000170?response_format=json) |
| 経産省 / 告示・内規等の一覧 | プロキシのCONNECTはHTTP 200、接続後のページ応答はHTTP 403。本文やPDFの来歴を登録できなかった。省庁HTML・PDFの経路は型とハッシュ検査を備え、私有領域で手元資料から登録できる。 [対象ページ](https://www.meti.go.jp/policy/safety_security/industrial_safety/law/denjikokuji.html) |
| 復元済み3科目カタログ | 理論・電力・法規それぞれで実文書1件と現行問題1件のID・revision・ハッシュ参照を読み取り専用で照合した。原典教材・DBはコミットせず、参照用のAI分析は `pending` のまま確認した。この試験で新規に専門確認済みとした実知識は0件。 |

## Z3採用判断とテスト

`z3-solver==4.16.0.0` を採用した。GitHubの公式版タグとPyPIホイールを照合し、
対応環境のmanylinux x86_64ホイール（31.7 MB）をSHA-256で固定した。
Linuxの同梱ライブラリを使用し、Python 3.12で新たな推移依存はない。
MITはホイールメタデータと公式版タグのライセンスで確認した。GitHub Advisory Databaseの
PyPI `z3-solver` およびリポジトリ名の照会では該当なし。OSVの直接照会はプロキシCONNECT
HTTP 403で未確認。SQLiteの再帰CTEで今回の到達性と伝播を実装できたためNetworkXの追加は不要だった。
[Z3公式リリース](https://github.com/Z3Prover/z3/releases/tag/z3-4.16.0) ·
[公式ライセンス](https://github.com/Z3Prover/z3/blob/z3-4.16.0/LICENSE.txt)

ソルバに渡せるのは型付きAST。各問い合わせは既定250 ms・100,000リソース刻みで、
AST全体は256ノード・深さ16、実数32変数・真偽32変数まで。既定上限と意図的に小さい予算の両方で
本物のZ3を実行し、壁時計の時間切れとリソース上限を別々に検出した。
32変数・64線形制約の試行では既定予算で6回が約0.55秒、1 ms予算で6回が約0.38秒、
PythonプロセスのピークRSSは約77 MiBだった。計測時間はモデル組み立てと複数の充足性問い合わせを含む。

新規仮想環境に両lockをハッシュ検証付きで導入し、\`pip check\` が通った。
既存162件と追加27件の計189件が26.37秒で合格。K3全組合せ、実SMT、境界・例外、意図的な型破損、
根拠・検証器の失効、旧承認の再投入、外部キー、欠損・旧版・循環、SQLite移行、
トランザクションの失敗注入と同時再試行を含む。

## Wave 1への引き継ぎ

- Source Analyzerから採用候補の原典ID・revisionと実際の公式照合を取り込み、理論の一分野を選んで独立専門レビュー付きの知識を登録する。実法令の適用・例外・経過措置と旧版の網羅性は未確認。経産省資料は認可済みの取得経路で入手できた時点で登録する。
- 初期SMTは量化・非線形・自動の単位換算・例外の自動解釈を扱わない。例外や経過措置が適用される場合は、対応する別規則の作成と独立審査が必要。電力・法規の実作問レシピは後続Waveで接続する。
- 新しい検証器・テンプレートは指紋を登録して、新revisionを参照するレシピと問題を作る。基盤の承認状態を既存の出題・編成入口へ接続するときは、毎回 `approval_status` と既存のA4条件を確認する。旧固定版の保全、固定・ランダム模試、非公開Webへの工程は次期計画に従う。
