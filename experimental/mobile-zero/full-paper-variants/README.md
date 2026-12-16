# 3案で同じ公式筆記過去問を比較
1 回路帖・2 ペース・3 しるし。同じ試験台帳・時間・配点・選択B・保存・受験・復習・分析を、同じ表示用JavaScriptで実行。三つのシェルで違うのはCSSと表示名のみ。旧来比較用のアクセス形式も受け付ける。比較案間で中断データを共有するが、正式な履歴には触れない。構成や内容、保存処理、採点器、セキュリティは変えない。
合成3問の比較原案は /test/design-study/ に別置き。フル過去問版・従来の採用プレビューは保全。
再現：既存の権限で保有する前版隔離Worker（build.pyの固定SHA）を入力する。

    python experimental/mobile-zero/full-paper-variants/build.py PRIOR_ISOLATED_WORKER.mjs CANDIDATE.mjs

入力・出力のWorker、問題本文、アクセス情報はこのソースに含めない。本番と合成プレビューへのマージはしない。
