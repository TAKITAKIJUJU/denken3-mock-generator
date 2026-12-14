# C用原典参照（非公開・オフライン、配信判定なし）

既存の固定版Python環境を使用する。入力も出力もGit作業ツリー外の私有領域に置く。
静止した既存SQLiteがあれば復元不要。復元する場合は指定チェックポイントを検証し、
SQLiteだけを**新しい**パスに出力する。正規化原本、旧版、旧検算コードを変更・起動しない。

```sh
umask 077
python -m denken3.c_source recover "$ARCHIVE" --new-db "$DB"
python -m denken3.c_source lookup "$SUBJECT" "$YEAR" "$TERM" --db "$DB" --number "$N" --private-out "$REFS"
python -m denken3.c_source frame "$PACKET" "$PIN" "$PAPER" "$KEY" --db "$DB" --private-out "$LEDGER"
python -m pytest -q tests/test_c_source.py tests/test_phase3_source.py
```

- 科目は theory / power / law、年度は西暦**年度**、期は first / second / annual。
  方式は公式公表筆記に限る。問番号を省略すれば対象回全体。原典版は
  `source_preflight.ARCHIVE` / `DATABASE` の固定版に限定し、異なる版なら停止。
- 復元は既存 checkpoint の安全な展開・全正規化文書とSQLiteの整合検査を再利用。
  既存DBの検索時はSHA-256・副ファイル・読取専用条件を確認。
  索引は現行revisionと出題履歴の組に限定する。期不明の件数は別集計し、
  欠問に割り振らない。同一大問の別回は別の ordinal / occurrence_hash。
  private-outは新規ファイルのみ、標準出力は件数のみ。途中失敗時は別パスに再実行する。
- 旧抽出物にある十項目の改変分析は照会可能な項目名のみを返す。担当者が必要な項目だけ
  対象item・revisionで元の私有カタログを参照する。自由文、外部コード、OCR解説、
  正答内容を生成器へ流さない。検算未確認、欠落、位置競合、回路指摘は解決まで保留。

## 別年度を追加する手順

1. [試験センターの公式一覧](https://www.shiken.or.jp/chief/third/qa/index.html)から当該筆記回の
   問題・解答・訂正情報と当時の受験案内を確認。保存済みPDFは既存の独立ハッシュと照合し、
   欠けた箇所だけ公的資料で補う。非公開CBT問題や出所不明の転載は対象外。
2. 私有の printed-c-1 パケットを作る。既存 `Sitting.rules()` を rules に置き、
   schema、method=written、sitting、session（公表試験日）、rules_hash（digest）、
   catalog（DB固定SHA）、paper_sha256、answer_sha256、acquired（取得日）、
   schedule_url、corrections_url、corrections、rule_pages、key_pages、source_cutoffを記録。
   ページ番号は表紙を含め1始まり。法規は原典基準日を記録。改変版の適用日・経過措置等は
   別途確認し、過去の正答を移植しない。別添の資料台帳に取得日、確認範囲、例外を残す。
3. rowsは同順の大問列。各枠はnumber（文字列）、section、group、points、paper_pages、
   positions（私有の公式解答欄順、単一正答のみ）。配点と選択範囲を表紙・設問見出しで
   独立に転記し、rulesと突き合わせる。欠損補完時のみ visual を追加可。
   kind=text/figure/table/mixed、page_images=各ページのPyMuPDF標準描画samplesのSHA-256、
   choices=小問ごとの肢数、checks=[source,all-options,figures-or-na,answer-table]、date。
   実際に人または担当者が紙面・全肢・必要図・解答欄を読んだ場合のみ記録する。
   ハッシュは読解の証明ではない。紙面が取れなければ空想で補完せず欠落扱いとする。
4. 転記を照合してからJSON正規化（denken3.models.canonical）に対するSHA-256を別管理し、
   復元時はそのPINを使用する。受領時にその場の実測値をPINとして代入しない。
   一致しても証跡の真正性・権利は自動判定されない。任意アップロード受付には使用禁止。
5. 紙面の再確認を要する結果を編集者へ渡す。position-onlyは位置とキーだけの候補、
   official-overlayは不足枠への公式画像参照であり、いずれも**一致認定・承認・登録ではない**。
   選択肢順が違う場合は順列まで記録し、未確認分を保留。法令・権利・改変・独立審査・登録は別工程。
   補正あり、複数正答、特殊な小問構成、現行契約に収まらない歴史的配点は独自解釈せずHOLD。
   公式一覧に訂正が見当たらない場合のみ none-found-in-listing とし、訂正不存在の証明には使わない。
