# CP33 過去問追加解説の先行反映候補（2026-12-25）

- 基準：CP28本番コード `e20cec72f20601cf8655ee62d9f8c5839ed59ca5`、CP28運用記録親 `e8f694ad416739ad8a36856c8fbc4e9f476e080e`。本番Worker `c701e557-3b69-4134-939b-0c781204f2d8` 100%、切戻し `b26862a6-1290-47bb-86b8-501a290c566b`。
- CP25 8ファイルから過去問追加解説だけをCP28最新表示に選択統合。新規模試/CP29模試用2WAY修復、CP30/32模試関連、CP31の同期・オフラインは完全対象外。既存模試の2WAY分岐はCP28と同バイト。テスト用のpast-explanationsモジュール参照だけ追加。共有枝変更なし。
- 実CP25復元候補389大問515採点欄、98回の全payload SHAとCP30/32台帳、CP28実問題の正答/選択B/複数正答/配点照合一致。保留候補index SHA `09bcd1ec44badcadd965f02adb0507ff9af8d7d13e100ad64c53a19ba6992d51`。admission `candidate-not-admitted` のまま。正式承認済みpin **なし**。
- CP30独立専門評価389 ADOPT（正式承認 false）、CP32 52 ADOPT、331台帳のみ、電力6大問7欄HOLD。CP33で電力6大問の実18タブ、旧正解番号対実番号・公式/物理・図を直接検証（S/A 0、2009年Q7 PDF補図端の軽微切れB級）。CP32の独立HOLDはCodexの独立判定前なので変更しない。
- Chromium 360x780実全389大問/1111既存タブ（理論電力333大問×3、法規56大問×2）、698 raster・1128 SVG・14100 MathML、エラー0。過去問105回1479大問1776欄140経路、旧模試3回100点、実capture 108/108 CP28バイト一致、隔離状態32、合成承認fixture実API41・Chromium5。既存103 Track AのCAS/pin保持。対象Node32 PASS。全Node/Python対象試験結果はCP33最終ZIP。
- 標準ビルドの実CP28配信envelope、active/resume、presentation pin `57cd2c52faaba9da8a08775003defc08de7479df70b221a51824a7f37109c911`、trackA pin `c1d6dfe0d21bd9b506c52a95238d4b64ce1182083b620313c3a78ec8154948a6` は不変。実モジュール25→26、変更entry/worker/publicationのみ＋past-explanations新規。no production release.
- CP25 prepare-reviewed-release.py は `cp25-independent-review-receipt/v1`、exact commit・draft hash、明示 `independent_STEP5B=PASS`、全389大問ごとの明示APPROVED/HOLDを要求。CP30/32は正式STEP5Bの代替でない。本人Android未完了、CP28限定例外を転用しない。Codexが独立判定/Android/必要試験を完了し、承認済みだけの正式pin化・別途反映ゲートを満たすまでHOLD。CP33では正式pin生成・D1/R2/Worker反映0。新たな履歴は既存CP28バックアップで上書きしない。
