# 年度別C：個別の改変制作、独立照合、年度登録候補

**この工程の最大判定は「判定資料が一致した私有候補」。配信は HOLD のまま。**
単独の Python ツールは専門承認、同意、公開権限、法令の適合証明を発行しない。
オフラインの編集担当、表示のみから検算する別担当、開示後に比較する同検算担当、
登録の承認者を区別する。CBT 側から外部AIを呼ばない。

## 1. 私有ワークスペース

リポジトリ外の本人限定ディレクトリを使う（例：端末上の暗号化領域、umask 077）。
実教材、OCR、鍵、調査台帳、権利記録を Git・一般公開・外部サービスへ送らない。
実行コードに教材を追加しない。入力例は `tests/test_c_producer.py` の
`draft` と `fixture`（後者の合成検算はテスト専用であり、実教材の承認には使わない）。
全CLIの最後の引数は、作業者が別管理した要求ファイル**バイト列**の SHA-256。
別担当の receipt は開示前に作業ディレクトリの外で固定し、
開示後も差し替えない。ハッシュが一致するだけでは署名にも独立検算にもならない。

1. 先に `denken3.c_source` の frame で検証した出典に限る。
   `対象科目-西暦年度-期.packet.json`（公式筆記資料の照合台帳）と
   `対象科目-西暦年度-期.ledger.json`（照合後、原典DBの対象年度索引）を同じ版で用意。
   同じ大問でも採用する年度・期・番号・原典revision・occurrence が違えば別物。
   部分的な小問のみ、競合、未確定の期、未検証の欠損は採用しない。
   記録媒体で選択肢順が違う場合は公式の位置→DBの位置を全肢で記録し、
   旧キーをそのまま使わない。原典が台帳に欠けた枠は S2 で公式画像を個別確認し
   official-overlay として記録したもののみ、ref=null、occurrence=editorial_pin、
   printed/permutation は空配列、topicReason 必須。元DBを上書き・承認しない。
2. `opened.json`（配列）に個別改変稿を作成。全体の表示は既存の row
   （stem, figure, solution_figure, parts）に揃える。小問ごとに prompt, points,
   number, columns, formula, choices（5件の id/text/math/cells）, correct（1始まり）,
   lines, rationales（5件）と必要に応じて既存 teaching を記録。法規は teaching の
   basis と referenceDay が必須。B は一体に作成し丸め前の引継ぎ等を明記。
   原典転載・選択肢の並べ替えだけを改変扱いにしない。機械的に判定不能な意味差や
   解説・図の正確性は独立者が確認する。難しければ不採用。
3. 各稿は id/author/revision（再制作ごとに増加）に加えて subject, sitting, day,
   source_paper, occurrence, topic（科目:原典主分野）, skill, change を保持。
   change は numeric/condition/inverse/structure/knowledge/law。
   plan に変更理由、物理条件、検算方法、図の有無、未校正/推定、副分野、
   小問別の単位・丸め・依存先（1始まりの先行小問のみ）を記載。source に照合資料の
   SHA-256（DB、規則、紙面・解答表画像、正答表）、ページ、対応順、原典参照を記録。
   法規の原典日 source.day と対象日 day は別。設備原理のみを equipment-only として
   別扱いにする。法令改変は原典・対象の一次資料版 originalLaw/targetLaw と
   例外要件 exceptions を必ず独立照合する。不確実な場合は HOLD。

## 2. 盲検、開示後の照合、再開

```sh
python -m denken3.c_producer blind "$PRIVATE" "$BLIND_REQUEST" "$REQUEST_SHA256"
python -m denken3.c_producer check "$PRIVATE" "$REVIEW_REQUEST" "$REQUEST_SHA256"
python -m denken3.c_producer package "$PRIVATE" "$SELECTION_REQUEST" "$REQUEST_SHA256"
```

- blind 要求は `{"opened":"<opened.jsonのSHA-256>"}`。書き出された blind.json の
  表示に正答の露出がないことを確認し、**表示稿だけ**を別担当に渡す。
  生成プログラムの再実行、元問の正答参照だけで独立検算とはしない。
- 開示前に preopen.json を封印。reviewer, blindSha256, indexOrigin=1,
  byId 内に blindHash, figHash, indices, holds, parts の各 visiblePartSha256,
  choice, unique, option_verdicts, method, judgements で表示された全肢を確認。
  その後初めて opened を開示して、postopen.json に同 reviewer、blindReceiptSha256、
  openedSha256、各稿の照合対象・結果・未解決事項を記録。
  明示的な全確認項目は `denken3.c_producer.CHECKS`。両方の holds が空でないと通らない。
  指摘を修正した場合は別revisionを作り、再度盲検から。異なる稿への使い回しは不可。
- check 要求は各ファイルの実バイトの SHA-256 辞書。キーは opened, blind, preopen,
  postopen に加えて、使用した全回の `科目:西暦年度:期`（ledger）と末尾に
  `.packet` を付けたキー（packet）。公式フレーム照合では既存の canonical/digest を併用。
  コンソールには集計だけ。結果は results/要求ハッシュ、証跡は evidence/個別ハッシュ、
  固定したスロットは slots/版付き識別子ハッシュ。同じ要求の再実行は同一バイトのみ許容。
  検算不能・法令不確実・誤答理由不足は holds に理由を記録した私有原稿のまま保管し、
  混在バッチで通過扱いにしない。独立に進める枠は事前に小バッチに分ける。
  複数の小バッチは同じ私有 evidence/ と slots/ を共有し、各入稿時に要求一式を別保存。
- package 要求は `{"revision":正整数,"proofs":["照合済み枠ごとの証跡ハッシュ",…]}`。
  毎回同一の年度台帳を使い、選択Bを含め各枠の一版ずつを選定。欠落・重複・別回混在・
  古い検算の差し替えを拒否。pending/年度と版のハッシュ に c-sitting-v1 を生成。
  これだけで受験可能にはならない。権利・法令・専門・表示・出典等の独立審査を経て
  別途信頼された登録票・期限・証拠ファイルを用意し、`online/c-package.mjs` に渡す。
  実教材を自己署名・合成登録票で通さない。旧受験版と履歴は変更しない。

## 3. 接続点・制限

- 個別作問の差し替え点は opened。専門エンジンが置き換える点は blind を入力とする
  独立計算と、開示後の照合。式文字列の eval、外部コードの実行、出版社OCR解説の転用なし。
  汎用専門ソルバ、汎用構造変換、難易度校正、権利の自動判定はしない。
  誤答理由の妥当性、数値変更の教育効果、解法の独立性は実際のレビューを要する。
- 証跡上の画像ハッシュは確認した描画物への参照。S3 で画像を再OCRしたり
  内容の同一性をハッシュで推論したりはしない。実レビューでは見た画像と一次資料を
  保全し、後から照合できるようにする。図のHTML等の受入は登録時にも再検証する。
- `python -m pytest -q tests/test_c_producer.py` は合成の複数回、任意選択、
  開示前後の不整合、欠損補完、法規日、原典位置・版、改稿時の再開、改竄拒否等。
  これだけで実問題が検算済み・CBT実受験済み・承認済みとはしない。
