# 基礎工事の再実行

このディレクトリは本番のパッケージに含めない。Python/Node のテストを同じ入口で有限実行する例： `python -B -m stage2.integrated.verify --suite production --suite quality --suite bench`（起点は tools/bank-foundation）。OSSのガード試験は `--suite oss`。実ライブラリ試験は [隔離実行の手順](../oss/README.md) に従う。nodeの実パスがPATHにない運用では `--node /absolute/pinned/node` を指定。各試験は最長120秒、デフォルト45秒、再試行なし。出力2MBで停止し、シークレット環境変数を継承させない。ダイジェストと件数のみ出力する。これはインターネットや任意コード実行に対するサンドボックスではない。自作の/確認した固定試験だけを起動する。

成功はテストの範囲に限る。NOT_RUN（スイートなし）・HOLD（スキップ、期限、上限等）・FAILは成功扱いしない。採点、AI呼び出し、R2登録、D1書き込み、監査受理、課金を実行しない。詳細は該当データを非公開で保持する端末の個別テストで確認する。
