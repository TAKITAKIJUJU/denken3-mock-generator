# CP26-PAST: 過去問そのままモード表示品質の全面修復（候補）

- 起点：`cp25/past-explanations-candidate-20261225` (`b810d358bffba7f8332d705e0458120883c19e6d`) を継承し、CP25の389大問・515小問候補解説および純粋2モード構成を保全したまま、表示層の根本不具合を修復する。本番反映・正式承認は行わず、Codex独立監査（STEP 5B）待ち（`HOLD`）。
- 根本原因と共通修正：
  1. **数式末尾の灰色の縦棒（1,771/6,405式で発生）**：`.source-math` の `display: inline-block; overflow-x: auto` によりCSS仕様上 `overflow-y` が `auto` となり、分数・添字・指数・根号・絶対値等の1〜2px縦超過でAndroid Brave/Chromiumが縦スクロールバーを描画していた。通常インライン数式を `display: inline; vertical-align: baseline; overflow: visible` とし、`fitWideMath()` で幅超過式のみ `.source-math-scroll`（`display: block; overflow-x: auto; overflow-y: hidden`）へ昇格する方式へ根本修正。`.review-formula` と `[data-explanation-2way] .math-display` も `overflow-y: hidden` を明示。数学的に必要な `<mo>|</mo>` 絶対値記号は100%保全（22/22確認）。
  2. **分数・添字・行間の視認性**：`.source-math math` に `math-style: normal` を適用して入れ子分数を含む1,096件の分数を本文サイズで明瞭化し、段落行間 `1.75` / 選択肢 `1.68` で日本語との混在可読性を改善。`online/owner-past.mjs` の `mathRuns`/`bareMath` を拡張し、`V_CC`, `V_BE`, `h_FE`, `v_gs`, `v_out`, `I_ab`, `R_ab`, `R_bc`, `μ_max` 等の複数文字添字（9件）をネイティブMathML化（`snake_case`識別子は非変換）。
  3. **組合せ選択肢の表形式復元（528欄）**：`online/past-presentation.mjs` に後方互換な任意 `part.table` / `question.tables` 検証を追加し、`online/owner-past.mjs` の共通 `extractCombinationTable()` で明確な見出し対応を持つ520欄＋原典照合済み8欄（計528欄）を採点・正答・選択肢テキストを一切変更せずに表形式へ復元。360px縦画面向けに固定「番号」列・行タップ選択・5列コンパクトラジオバー（48px以上）と既存拡大ダイアログを統合。
  4. **問題文中の表・OCR折返し・半角空欄**：原典照合済みの9大問の文中表を宣言的 `stemTables` として表化（既存 `th:first-child { white-space: nowrap }` による列重なりも解消）。`normalizeDisplayText()` で文中の機械的PDF改行・半角カタカナ空欄 `(ｱ)`・不要空白を表示投影のみで安全整形。
- 候補オーバーレイ（R2未投入・ローカル検証済）：
  - CP22 pin `43564ff1640536a287dbb1dd65e700d44acae035f1b3aa44940c9b509199064d` → CP26候補 pin `57cd2c52faaba9da8a08775003defc08de7479df70b221a51824a7f37109c911`（変更70シャード＋index＝71追記候補オブジェクト、CP22修復図版151問全保全）。
  - 個別原典修復：`<mo>-</mo>`→`<mo>−</mo>` 501箇所、`theory-2026-first-q9` フェーザドット9箇所、`power-1996-annual-q11` `km`立体化、`theory-2017-annual-q15(a)` 5肢・`theory-2010-annual-q8` 5肢のPDF照合MathML化、`law-2026-first-q8` 浮遊見出し除去＋3列表化、無見出し組合せ表7欄、問題文内表9問。
- 検証と保留境界：
  - Chromium 360×780 全105回・1,479大問：`docOverflow=0`、`mathAutoOverflowY=0`、`mathYOverOnScrollable=0`、絶対値`|` 22/22可視、組合せ表528、文中表9、タップ44px未満0件。320/360/390/412px 受験・復習ともはみ出し0件。
  - CP25候補解説：389大問・1,111タブ全件Chromium 360×780実描画エラー0・はみ出し0（pin `09bcd1ec44badcadd965f02adb0507ff9af8d7d13e100ad64c53a19ba6992d51` 一致）。
  - 本人Android実機（AQUOS R6 / Brave）確認、Codex STEP 5B独立監査、CP25解説専門承認は未実施（HOLD）。
