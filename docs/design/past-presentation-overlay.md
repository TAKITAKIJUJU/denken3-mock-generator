# 過去問・本人専用の表示差分 v1

この層は採点原本ではない。所有者の認証と既存の教材・版・attempt の照合が済んだ後に、過去問モードの表示項目だけを差し替える。古いアーカイブへの書き戻し、D1 の更新、第三者への共有、新しい Worker binding はない。データ・原典・鍵・本番 pin は Git に入れない。

- 格納先：既存の private BANK の `cbt/private-past-presentation/v1/<sha256>`。index と paper のどちらも非圧縮 UTF-8 JSON の**保存バイト列そのもの**を hash する。
- index：`{schema:"past-presentation-index/v1",papers:[{identity,sha256}]}`。同一 identity は一度。オーナー版の個別ビルドでのみ、検証済み index の digest を `--past-presentation-pin` で埋め込む。リクエスト、ファイル名推測、年度の一致だけで読み込まない。pin なしは完全に無効。
- paper：`{schema:"past-presentation-paper/v1",identity,questions:[…]}`。対象大問だけを含む。manifest から一致する版がない、大問が含まれない場合、もとの版を使用。対象 shard の一つでも検査に失敗すれば**その shard 全体**を採用しない。診断に教材を出力しない。
- archive identity：`{catalog,archive}`。年・期やURLではなく、**元の圧縮 archive バイトの完全な digest** と catalog の組。読み取り元の元データの hash 照合は従来通り。
- legacy identity：`{catalog,members:[…]}`。コース全体の順序付き member digest。各大問は元の member binding と row 本体の object digest まで固定する。
- 大問：`{position,number,member,object,stem,figure,parts}`。position はその版の配列上の1始まりの位置、number は原典の問番号文字列。抜粋回では等しいとは限らない。archive の member と object は null。legacy では対象位置の両 SHA が必須。
- 小問：`{number,correct,order,sourceIds,prompt,choices}`。correct は1～5の**原本との照合用**で採点には使わない。order は凍結 plan の各肢 ID、sourceIds は元 row の各肢 ID（元々ないときだけ5個の null）。小問番号と配列位置も照合。choices は必ず異なる5個の表示フィールド。採点、保存、再開は元の同じ位置/ID。
- stem/prompt/各肢は run 配列。plain text は `{text:"…"}`、数式は `{alt:"読み下し",math:{tag:"math",children:[…]}}`。prompt の空配列は可。数式ノードは文字列を1つ持つ mi/mn/mo/mtext および mrow/msqrt/mfrac/msub/msup/msubsup/mover の閉じた構造。HTML・生 TeX・外部参照は渡さない。
- figure は null または宣言的な SVG 木 `{tag:"svg",attrs:{viewBox:"0 0 300 160"},children:[…]}`。許可ノードは svg/g/title/text/line/rect/circle/ellipse/polyline/polygon/path。全ノードが tag/attrs/children のみを持つ。属性値は文字列、座標・色等は列挙した安全な値だけ。style、任意の名前空間、リンク、画像データ、イベント、スクリプト、foreignObject は不可。SVG/XML 文字列を直接受け付けない。図を必要とする問題の figure を単に null にして合格としない。
- 由来の独立確認（元 PDF と公式解答の固定、本文・数式・図・各肢・正答・順序の照合、図の視読確認など）は別の私有台帳に残す。形と hash の一致は**内容の正しさの証明ではない**。照合できない大問は従来表示のままで、テキスト化済みに数えない。
