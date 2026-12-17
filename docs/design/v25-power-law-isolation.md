# v2.5 電力・法規：分野別演習とオリジナル模試の隔離検証

基準コミット：`7349a69771f293254cb467d1ce16ef42e8ae61e6`。
教材・過去問本文・比較コーパス・主張の検証作業ファイル・画面画像はこのリポジトリに含めない。
本番 Cloudflare の R2・D1・Worker、学習履歴、公開範囲は変更しない。

## 形式と基準日

- 令和8年度の[問題作成方針](https://www.shiken.or.jp/ecee-overview/news/upload/R08denkenpolicy.pdf)
  と[上期の公式配点表](https://www.shiken.or.jp/chief/upload/20260830_ch_third_a01.pdf)を照合。
  電力は A14×5点、B3×(5+5)点の17大問・20欄・90分・100点。
  法規は A10×6点、Bの小問が (6,7)、(6,7)、(7,7) 点の13大問・16欄・65分・100点。
  いずれも必須B。法規の基準日は同年[公式問題](https://www.shiken.or.jp/chief/upload/20260830_ch_third_q04.pdf#page=4)で2026-04-01。
- 原典の比較母集団は、隔離復元済み電力539・法規310の出題位置。反復出題を含み、
  文言比較は回路同型・意味的同一性・難易度を保証しない。出典PDFの本文はレビューに転載しない。
- 計算肢は有効数字3桁の工学表示として比較し、2%以下を除外する。
  知識の文章肢に工学表記や数値肢の2%を適用する代わりに、一次根拠と条件・例外から一意性を判断する。
- 法規の基準日が指定と違う、根拠版が未照合、範囲外の例外が残る、表示設問と判定ルールが不一致なら保留。
  規程の明示された範囲の学習用で、現場個別案件の適合証明とはしない。

## 隔離と表示

既存画面の開始・採点・復習をMiniflareのローカル環境で確認する。
試験相当の難易度を校正したことや本番で利用可能な正式供給を意味しない。
オリジナル模試をテスト専用の固定コースで接続すると、正式配信証跡を付けないため
既存シェルの履歴表示に「旧D」が出る場合がある。正式な受験履歴には書き込まない。
ブラウザの360×780検証はAndroid実機の代替ではない。

## 再実行

既存 v2.5 環境（Python、Node、pandapower、Playwright 等）を使用する。
復元入力と生成出力はリポジトリ外のアクセス制限されたディレクトリに置く。
`tools/rebuild_sector_corpora.py --help` は、既存の過去問復元データ・正本索引・
公式バイト固定PDFから、出題位置別の比較用JSONLをローカルで作る。正答は出力しない。

```sh
python -m denken3.engine_foundation.sector_assembly \
  --subject power --corpus /private/power-corpus.private.jsonl \
  --knowledge-assets /private/knowledge-assets --private-dir /private/output \
  --seed 20261218 --draws 8

V25_METI_PDF=/private/meti-r7-11-20.pdf python -m denken3.engine_foundation.sector_assembly \
  --subject law --corpus /private/law-corpus.private.jsonl \
  --knowledge-assets /private/knowledge-assets --private-dir /private/output \
  --seed 20261218 --draws 3
```

数値法規の一部はMETIの令和7年11月20日版（20251104保局第2号）の文書ピンが必須。
所有者の保存版PDFは版・対象条項を公式掲載版の条項と照合した。
直接の政府配信PDFとバイト単位で同一と確認したものではない。
著作権・一次根拠の版状態、想定する範囲、例外未確認を区別する。

同一実行で模試が成立した場合、分野別演習にはその模試と同一の物理ケース・
正規化表示本文を入れない。同系列の別の数値条件は対象にできる。
不足時にこの除外条件は緩めない。
