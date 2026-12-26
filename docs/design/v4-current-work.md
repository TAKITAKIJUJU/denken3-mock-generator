# v4 現行仕様・作業別参照と再開の入口

**基準日 2026-12-26 JST。** 現行方針・技術契約の要約と参照ルーター。作業開始時は最新オーナー指示と実測HEAD/本番を優先する。既存正式仕様・検証・承認記録は上書きせず、進捗は専用台帳を更新する。

## 現行の完成範囲

- 電験三種合格が目的。理論・電力・法規、機械なし。過去問を当面の学習中心とする。35回×3科目＝105回、1,479大問・1,776採点枠、140採点経路を維持。フル/抜粋、旧配点、選択B、複数正答を区別する。
- 「過去問そのまま」「オリジナル模試」の2モード。旧分野別演習45問の資産・採点・履歴は保全し、新規導線/増刷停止。新機能追加なし。模試9回（各科目3回）は初期正式配信目標で固定上限ではない。既存公開/再開専用/隔離候補は別管理。
- Moto g53j主端末、AQUOS R6併用。Android Brave、白背景、通常文字黒、縦画面。主検証幅360/393/412 CSS px、実機とブラウザ相当を区別。軽量SVG、図表拡大、CP42直接復習、CP44問題文の段階サイズ・改行、CP45初期ちらつき防止を保全。旧320/390等は変更影響に応じ追加回帰。
- CP38成績分析・CSVは過去問限定。年度カード・履歴・復習導線保全。CP37で新規オフライン受験/教材取得を廃止したが、オンライン永続再送・PIN/パスキー・旧未送信データ・履歴救済を維持。
- Codex主体。Dot・Gemini Taskの完了済み成果を再利用。当面Antigravity/AI Studioは使わない。旧「Dot90% / Codex10%」は履歴。専門独立監査・STEP5B・本番明示承認を省略しない。S/A解消、Bは必要に応じ記録、十分な品質で開発凍結。既存工程による教材増刷可。

## 確認済み現在地（固定基準、次回は live 再確認）

|項目|状態|
|---|---|
|実稼働 CP45|code 80458701f276df21cbc80a9c6a3725439ab8835f、Worker c2c50bcb-3b82-46dc-bc87-8fa460c438d5 100%、直前切戻し CP44 d502daf8-83bc-41f7-955f-11786098b656。開発枝とは別。|
|開発 v2.5/engine-foundation|C1〜C4 実装・非配信検証済み 64fbb6b68493fd0eedf5e67160a05ccbc4d33ea9。[C1〜C4台帳](cp43-progress.md)。CP45と未統合、正式承認・配信未実施。|
|CP40|実稼働詳細解説1,248大問・1,512欄。原本SHA保全。|
|CP41|残231大問・264欄技術回帰済み、専門・正式承認条件HOLD。別枝 ca87f367605483db8613de3255824417d56bb7b4。CP43承認とは別。|
|CP43 4系統|Gemini Task成果提出、Dot受入監査・修正・統合準備・引継ぎ完了。固定ZIP CP43_DOT_FINAL_PRIVATE_20261226.zip SHA-256 0bddcfe6a4bc0b96f034316d2f395376d25f4a25fb9f77513cb135c977ad00f9。未承認・非配信。|
|模試|既存配信3回。CP27候補9回・C4試験候補・Gemini8枠pilotは非配信HOLD。9回正式確定は後続。|

CP43 ZIPは公開Gitに格納しない。非公開Driveリンクはオーナー指示/固定引継ぎを使用。旧RESUMEの「最新本番CP38」等は過去時点の証跡で現在地ではない。

## いまの CP43（Persistent mode の範囲）

**4系統の解説全面改善に限定。** 教育品質・専門的正確性、理由/物理意味/解法選択、分数・複素数・途中式・数式変形、誤答肢、2WAY、共通解説エンジン、予備校水準の解説UI、Android最適化、認可・互換・関連回帰。作問エンジン/生成アルゴリズム、本試験再現性の全面改善、サイト全体再設計、最終総合監査・凍結は後続。

- ZIPの01_CODEX_EXECUTION_PROMPT.txt、02正式仕様、03/04/05機械照合・HOLDから開始。1,776欄全機械照合、126欄限定の意味確認（理論24/電力51/法規51）を区別。対応1,754欄・不足22欄・範囲外32欄、候補側正答番号不一致55欄、修正draft120件（23件修正後隔離コンパイル、97変換HOLD）。全件意味・法令承認未了。既存採点の誤り55欄という意味ではない。
- C4を最大限再利用。ZIP 08のCP45+C4隔離提案はCP45基準、C4入り枝に重ねて適用しない。CP43とCP44/45がCSSを競合追記するため両立させ、既存修正を失わない。実装方式/順序は品質と保護条件を満たす範囲で判断。
- 06/07のスキーマ差分・preview-only候補、09/10の画面・回帰・電験専用Skill、11の模試契約・セキュリティ（非公開、ネタバレ禁止）を必要に応じ利用。CP43承認索引は未登録。draftの自己主張や機械検査で承認しない。CP41のHOLDを流用解除しない。

### CP43 技術契約（詳細は同梱正式仕様）

構造化authoring JSON explanation-blocks/v2（意味・LaTeX記述）→ Python3.12ビルド時コンパイル・Lint/独立検算（Pydantic/latex2mathml/SymPy等は正式仕様と実依存を確認）→ 検証済みcompiled artifact → Workers＋Private R2/D1認可 → Vanilla ESM独立レンダラー＋専用スコープCSS＋既存CBTシェル。ネイティブMathML中心、表現困難な例外のみビルド時静的SVGまたは互換表現。2WAY（詳しい解説＋実戦攻略）、v2/v1/legacy fallback、旧HTMLの良質な手法継承。

C4実ABI cp43-compiled/1 と正式v2の差は未確定。形式・出典・法規DELTA-06・選択肢正誤/否定形・asset/path・承認enumを独立検証。認可済み・採点済み・正しい版と所有者にだけ表示。生XMLの未検証挿入・未知型の黙殺・形式的な数式一致は不可。MathML 32KiB UTF-8/深さ64、SVG許可リストを守る。React等、KaTeX/MathJaxランタイム、Web Components移行、新規外部UI依存は今回対象外。技術選定経緯と全型定義は同梱 Cp43 Integrated Design Specification.txt、Chatgpt Handoff Denken3 Explanation Architecture.txt の必要節を確認。

## 作業別の参照（常時全文不要）

|作業|先に見る資料|実装・検証の入口（現行HEADで存在/差分確認）|
|---|---|---|
|CP43解説・数式・図・UI・認可|上のCP43節、固定ZIP、[C4](cp43-progress.md)、[電験Skill](../../.agents/skills/denken-explanation-audit/SKILL.md)|denken3/cp43.py、requirements-cp43.txt、templates/personal-practice.js、templates/production.css、online/worker.mjs、tests/test_cp43_compiler.py、online/cp43.test.mjs|
|CP41承認・既存解説|オーナー提供CP41固定候補/HOLD/復元資料、[CP40限定反映](v4-cp40-owner-limited-past-release-20261226.md)、[CP34先行例外](v4-cp34-owner-limited-past-release-20261225.md)|online/past-explanations.mjs、online/past-explanations.test.mjs、原典・法令・140経路|
|作問・編成・模試品質（後続）|[v26自然再現](v26-natural.md)、[系列拡張](v26-series-extension.md)、[法規系列](v26-law-series.md)、[v3.1補足](2026-12-11-v3.1-supplement.md)、必要節のみ[研究監査原本v3.0](../../電験三種_模試自動生成_Codex実装原本_v3.0_研究監査補足版.txt)|denken3/engine_foundation/v26/、tests/test_v26_engine.py、tests/test_v26_series.py、独立ソルバ・知識命題・OR-Tools、既存在庫照合|
|過去問・原典・復旧データ|[原典カタログ](../catalog/README.md)、[抽出仕様](../catalog/gemini-extraction.md)、[R2実測/復元](../catalog/r2-backup.md)、[CP21境界](v4-cp21-past-release-boundary.md)|online/past-presentation.mjs、online/past-accepted-ordinals.test.mjs、online/past-archive-compat.test.mjs|
|同期・履歴・分析・復習|[CP36同期](v4-cp36-cp31-integration-20261226.md)、[CP37オフライン停止](v4-cp37-offline-retirement-20261226.md)、[CP38分析CSV](v4-cp38-dashboard-20261226.md)、CP42/44/45固定成果|online/past-history.mjs、online/sync-rescue.test.mjs、online/past-history.test.mjs、該当UI|
|正式完了・反映・切戻し|[v4正式要件](v4-requirements.md)、[14ゲート](v4-cp23-two-mode-retirement.md)、[本人運用](v4-personal-operations.md)、[復旧・R2](../catalog/r2-backup.md)、最新実稼働と本人承認|tools/production_cbt.py、online/owner-auth.test.mjs、関連全回帰/Android、固定バックアップと切戻し版。旧運用文書の状態は現行と区別。|

旧[工程1](v4-phase1-progress.md)・[工程2](v4-phase2-progress.md)・[工程3](v4-phase3-progress.md)台帳、[RESUME](../../RESUME.md)、Phase0/旧Wave監査は該当証跡・旧版互換に必要な時のみ読む。旧A〜F/5画面/ログイン不要所有者方式、旧収録目標/空バンク、オフライン機能、旧担当・「最新」という旧見出しを現行機能や承認と解釈しない。

## 品質・実行環境の補足（該当工程のみ）

- 原典・権利・年度期・適用法令・正答・配点・独立検算・図/式/単位・否定形・選択肢一意性・誤答理由、保存版と失効/再開を検証。数式量・図数・テスト数自体を目標にしない。
- 本人認証は認証情報とセッションの分離、長いランダムトークン/期限、HttpOnly/Secure/SameSite=Strict、8桁PIN試行制限（連続5回失敗時ロック、全端末共通）、パスキー独立経路を保護。使い捨て合成値で検証、実PIN/履歴をログに含めない。
- 作問旧S0〜S8は環境/固定版チェック→原典照合→型付き設計→検算/修正→固定版ブラウザ検証→再開記録。固定模試は選択B各経路の正答位置分布を検査、同位置3連続または4件以上かつ4割超は編集要確認。数値肢の安易な昇順化禁止、変更時は安定ID・別固定版・再検算。
- 既存ロック（requirements.lock、requirements-v25.lock、CP43追加requirements-cp43.txt）、Linux/Python3.12、Node/Miniflare、Chromium/Playwrightの実可用性確認。依存環境/ビルド変更は今回提案止まり。全セットアップを機械的に反復せず、必要なpytest/Node/描画群を実行。既存環境HOLDでテスト削除/無効化禁止。
- Skillは解説品質用の電験専用1つ（必要時参照、外部実行依存なし）。Impeccable、UI/UX Pro Max、Vercel Web Design Guidelinesはタップ領域・コントラスト・余白・長文可読性・フォーカス等を参照する候補。CP43引継ぎ10のライセンス/実指示調査を再利用。大量導入・外部コマンド無条件実行・依存/スタック変更不要。

## 後続の依存関係（順序はCP43完了時に再決定）

1. CP43 4系統解説・共通エンジン・認可/互換/関連回帰、独立専門確認。正式承認前に本番反映しない。
2. CP41残存HOLD原典・法令・独立承認を解決、CP43互換と既存解説保全（必要に応じ別枝で直列/並行）。
3. 作問エンジン・生成アルゴリズム、模試9回の本試験再現性・正式品質確定（旧候補、既存配信3回/再開専用、未使用seedを分ける）。
4. 最終総合監査・S/A解消・14ゲート/STEP5B、オーナー承認後の本番反映/動作確認・Android実機確認。十分なら正式完成・開発凍結。

「未実施 / 実装済 / 技術検証済 / 独立専門承認 / 本番反映 / 実機確認」を分ける。完成済みの主張ではない。Dot成果は再実施不要、基準commit・入力SHA・検証条件が変わる範囲だけ再検証。新たな重大欠陥は必要な修正・独立検査を行う。
