# 年度別Cの増分制作と再照合（私有・オフライン）

この手順の最高到達点は**独立検算と照合した登録候補**。配信承認・専門合格・難度校正は発行しない。受験時に作問しない。履歴DB・原典を書き換えない。

## 1. 現物を用意する

既存 [原典手順](v4-c-source.md) と [制作手順](c-producer.md) を使う。作業場所はGit管理外の本人限定領域、umask 077。直近の索引、公式紙面・解答、適用時点、配点、訂正資料を対象回だけ確認する。当該回を `$TAG`（例：`科目-西暦年度-期`）として次を置く。

- `$TAG.ledger.json` と `$TAG.packet.json` は以前と同じ照合台帳と公式転記。公式解答表PDFのハッシュが正しくても転記ミスがあり得る。**別担当で原典画像から独立に全欄を再読**し `$TAG.transcript.json` を固定する。フィールドは sitting, answer_sha256, key_pages と rows。rows は番号順の配列で、各要素は number（文字列）、positions（公式順の1始まり整数配列）のみ。選択Bも除かない。初回転記をコピーして二重入力扱いにしない。ハッシュは入力外で別保存。意味や独立性の保証ではない。
- 旧証跡を使う場合は元の `evidence/` を不変コピー。新たに着手した稿だけを配列 `opened.json` に置く（任意）。旧稿訂正では同一idのrevisionを上げる。増分再制作の単位は**大問全体**。過去の照合結果を他の小問や別の原典版に流用しない。
- 独立保管した要求ファイルに次のキーを置く：`kind`（real / synthetic）、`sitting`（科目:年度:期）、`set_id`（別内容の固定演習セットID）、`revision`（そのセット内の正整数版）、`targetDay`（法規以外null、法規は独立確認した対象日）、`ledger`, `packet`, `transcript`（各ファイルのバイト列SHA-256）、`proofs`（再利用予定の同じ回・台帳の枠別証跡ハッシュ配列。初回は空）。編集稿があれば `opened`（ファイルのSHA-256）も指定する。

```sh
python -m denken3.c_workflow "$PRIVATE" "$REQUEST" "$REQUEST_SHA256"
```

出力は `work/$REQUEST_SHA256/`。同じ版・要求では同一バイトの再利用だけ許容。変更時は要求が変わる。集計は処理時間、枠数、欄数、差分、承認発行数0のみ。表示稿、編集稿、証跡や警告の詳細は公開しない。

1. `plan.json` の state を確認。edit=未着手、source-hold=原典不足、revise=警告・版衝突など、blind=独立判定待ち、reuse=同一稿・原典版・既存証跡の再読成功。reuseも正式承認ではない。`gaps` は独立照合証跡が揃っていない大問数。中断時はこの状態と入力ピンから続ける。機械実行時間には人手・独立検算・法令調査等を含めない。
2. `edit.json` は不足枠だけの未記入テンプレート。構造、索引識別子、許可された分析項目の**名前のみ**を利用して、内容を個別に執筆。公式正答・肢対応、原典確認印、ラベル、正解、検算方法、依存、単位、丸め等は自動補完しない。法令や難度を推定で埋めない。AI自由記述、OCR解説、旧コードを入力しない。
3. 通常は公式→DBの全肢順対応を優先。競合・抽出不備・年次曖昧などでDBから照合できなければ、その候補を台帳に残したまま**公式の紙面・全肢・図と正答表を直接確認した別証跡**を使える。元DBと同一認定しない。欠落枠の従来の official-overlay は変更なし。候補のある競合等への補完では source.ref=null、source.printed と source.permutation は空、occurrenceは当該枠のeditorial_pin、topicReasonを記す。通常の紙面・解答表版、描画ハッシュ・ページの記録に加え、source.paperOnlyに editorialPin, reason, reviewer, date, checked（source, all-options, figures-or-na, answer-tableの順）を記録。別担当の開示後確認に paperOnlySha256 = digest(source.paperOnly) を追加。実画像・根拠は私有保管し、確認できなければHOLD。
4. `review/<大問稿digest>/` が再盲検単位。独立担当には `blind.json` **だけ**を切り離して渡す。編集者側のファイル・ログでヒントを与えない。事前に表示・選択肢・図を点検。担当者が検算結果を外部固定した後だけ開示し、既存 `c_producer check` を各小バッチに実行。確定した証跡の実ファイルを私有evidenceへ不変統合し、proofsを更新。変更なしの枠は再盲検不要。表示警告があれば承認待ちに数えず改稿・再検算。複合表示は一律に安全認定せず、未対応表示はHOLD。正答・解説・図の変更も新しい稿とする。
5. 全枠が揃うと `package-request.json` が生成される。要求ピンを別管理して `python -m denken3.c_producer package "$PRIVATE" "$SELECTION_REQUEST" "$REQUEST_SHA256"` へ渡す。新形式は従来のproofs, revisionに set_id と transcript が必須。`pending/digest([sitting,set_id,revision])` の c-sitting-v2 は独立転記のSHAも含む。**登録ではない**。同一内容を改名しただけでは独立した練習版にならない。別担当が権利・規則・期限・照合証跡・転記・全体一貫性を確認し、当該組合せそのものに新しい許諾を出した場合のみ登録。旧v1読取は保全。独立転記検査はこのPython制作経路の機能であり、独自入力や従来のNode合成試験の転記真偽を保証しない。

## 2. 専門開発の交換箇所

- Source は c_source＋年度フレーム＋独立転記＋plan の対象枠だけを Source Analyzer へ。個票の使用範囲と外部コード不実行を維持。
- Recipe / Blueprint / Direct AI / Knowledge Graph は Problem Mutator、Parameter Solver、Distractor から編集稿へ転換する候補。現状の手入力と限定計算を再利用。汎用探索・構造変換・法令推論は未実装。
- Independent Solver は blind の視認情報から別立式か全肢判定を先に固定。単位、丸め、B依存、法令基準日、経過措置、例外も含む。作問器を正解オラクルに使わない。判定不能はHOLD。
- Quality Gate は開示後照合・警告・専門審査・権利・署名の段階を分離する。Similarity / Difficulty は数値差だけの同型、同原典別技能、推定と校正を区別。Exam Assembler は完成済み固定セットの範囲のみ。異なる変種の組合せを自動承認しない。
- 回帰起点は同じ公式PDFで一部欄だけ取り違えた転記、知識肢の限定語による漏れ、複合肢、Bの一部訂正、版と表示稿の食い違い。`python -m pytest -q tests/test_c_workflow.py tests/test_c_producer.py`。これは工程検査であり、意味上の難度・品質・正解を自動認定する検査ではない。
