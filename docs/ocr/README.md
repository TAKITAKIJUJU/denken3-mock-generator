# 画像型PDF向けの追加環境

2026-12-10 UTC、Codex Cloud公開版 `cecfgver_6b1a62037520819ca743d7e9c6e44a88`。
仕様書v3.0研究監査補足版の D1、A7、A8 に従い、PDF本体を複製・共有せず、
ページ・抽出領域・原典SHAと確認状態を記録する方式を、合成資料で検証した。
既存のPhase 0a・0bとは別のPython仮想環境を使用する。この作業で実資料は処理していない。

## 比較と採否

| 候補 | 日本語・数式・領域への適性 | 今回の判断 |
|---|---|---|
| Tesseract 5.5.0＋tessdata_best 4.1.0 | 日本語LSTM、単語単位のTSV座標・確度、CPU処理。式や回路の意味解析は別工程 | 横書き日本語に採用。fastモデルでは合成見出しが空になったためbestを選んだ。縦書き・英語モデルは取得とロード一覧まで |
| RapidLaTeXOCR 0.0.9＋ONNX Runtime | 数式の切り出し画像からLaTeX候補をCPUで生成。日本語・ページ構造解析は別工程 | **手動照合用の試験採用。** GitHub配信のモデルを固定できた。拡大率や画質で平方根の作用範囲を誤るため、正答や索引の根拠にはせず人の確認を必須にする |
| OpenCV＋PyMuPDF | PDFの画像化、余白による読み順候補、水平・垂直ストロークから回路図候補を抽出 | 採用。今回の一列構成に適する。複数段や縦書き、斜線・曲線主体、表と回路の区別、回路接続の解釈は未検証。図の領域確認に原画像を用いる |
| PaddleOCR 3.8.0 | 日本語、多言語認識、PP-Structure 系による読み順・表・数式検出 | 今回は未導入。Python要件を満たす一方、試行した公式モデル配信ホストがこのCloudのプロキシで403。複雑な紙面で軽量構成が不足した場合の比較候補 |
| Pix2Text 1.1.7 | 数式検出・認識とレイアウト解析。日本語テキスト用のモデルも別に確認が必要 | 今回は未導入。仕様書に挙がる候補。標準資料が案内するHugging Faceへの接続が拒否され、モデル取得・版固定に至らなかった |
| Docling 2.157.0 | PDFの構造・読み順・表・数式、OCRバックエンド選択。単一欄の試作を超える用途向き | 今回は未導入。Python要件を満たす一方、モデル取得経路とCPU・ディスク消費をこの環境で未検証。複数段や表のある実資料で再評価する候補 |
| RapidOCR 3.10.1 | Paddle系の軽量ONNXテキストOCR。日本語モデルの選択が必要。専用の数式解析は別工程 | 代替候補。今回採用したTesseractと同条件で実資料の日本語精度を比較して判断する |

未導入候補は上流文書・配信元・PyPIのメタデータから比較した。認識精度や速度を
横並びで測定していない。構造抽出のベンチマークは既知の一列ブロック順を使って
日本語と式を振り分けた。未知ページで領域種別を自動識別する機能は未検証。

出典は [Tesseract](https://github.com/tesseract-ocr/tesseract)、
[PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)、
[Pix2Text](https://github.com/breezedeus/pix2text)、
[Docling](https://github.com/docling-project/docling)、
[OpenCV](https://github.com/opencv/opencv)、
[RapidOCR](https://github.com/RapidAI/RapidOCR)、
[RapidLaTeXOCR](https://github.com/RapidAI/RapidLaTeXOCR)。

## セットアップと再検証

リポジトリのルートで実行する。Linux x86_64 / Python 3.12のホイールと、
既存のTesseract 5.5.0を対象とする。合成資料の生成には既存の `pdflatex`、
Noto Sans CJKとDejaVu Serifも使う。TesseractとTeXはCloud既存バイナリ。
Python依存29件とモデル7ファイルは、それぞれのロックからSHA-256を照合する。

```bash
bash tools/ocr/setup.sh
ocr_root="$PWD/.ocr"
unshare --user --map-root-user --net env OMP_THREAD_LIMIT=2 HF_HUB_OFFLINE=1 \
  "$ocr_root/venv/bin/python" tools/ocr/smoke.py \
  --models "$ocr_root/models" --output "$ocr_root/clean"
unshare --user --map-root-user --net env OMP_THREAD_LIMIT=2 HF_HUB_OFFLINE=1 \
  "$ocr_root/venv/bin/python" tools/ocr/smoke.py \
  --models "$ocr_root/models" --output "$ocr_root/degraded" --degraded
```

合成PDF、図の切り出し、認識候補と座標を含むJSONが各出力ディレクトリに作られる。
鮮明版の確認では終了0。ぼかし・JPEG圧縮版の確認では平方根の範囲の誤認で終了1。
両方とも `needs_human_review` として保存する。数式の高さ40px・96pxの候補を
両方提示し、式全体の意味を原画像と照合する。候補のうちどれが正しいかを実資料で
自動判定する機能はない。合成資料の候補率は採用判断の予備結果であり、実資料の精度は未測定。

## 環境と実測

| 項目 | 結果 |
|---|---|
| CPU・メモリ | AMD EPYC 9V74、見える論理CPUは3、cgroup割当は2コア相当。メモリ上限8 GiB。CPUExecutionProviderで推論 |
| ストレージ | 実装開始時の空き約6.7 GiB。クリーンセットアップ後の仮想環境476 MiB、固定モデル192 MiB |
| ネットワーク | PyPI・GitHub raw／releasesから取得成功。Hugging Faceと試行したPaddleモデルホストはCONNECT 403。推論はネットワーク名前空間を切り離した状態で実行 |
| 合成テスト | 鮮明版と軽微劣化版ともに、日本語2ブロックは空白差を除き完全一致。文字・式の6領域を検出し、回路の配線外接矩形のIoUは両方0.975。余白を含む図の切り出しにラベルが収まることも確認 |
| 数式候補 | 鮮明版は先頭候補3/4、候補内4/4。劣化版は先頭候補2/4、候補内3/4。劣化版の平方根で作用範囲の誤りを検出。分数、複素数、上下付き文字も個別に記録した |
| 処理時間とメモリ | モデル初期化を含む読取1ページは鮮明版7.26秒、劣化版3.68秒。Pythonプロセスの最大RSSは約454／445 MiB。子プロセスの個別最大RSSは約206／205 MiB |
| 既存環境 | セットアップ後、監査済みの既存仮想環境で82件すべて合格（36.11秒） |

環境の公開設定や許可ホストの追加は不要だった。追加の環境設定ドラフトは作成していない。
計測値は単一ページのもので、31年分の実行時間・ディスク所要量の見積りには使用しない。

## 脆弱性、ライセンス、再現性の範囲

- 固定29件の `pip check` は成功し、バージョン別PyPIアドバイザリおよびGitHub Global
  Security AdvisoriesのPip対象に該当0件。OSV APIとDebian Security Trackerはプロキシで
  403となった。Debianのネイティブコードやホイール同梱バイナリまで含む完全なCVE照合は保留。
- Tesseractとtessdata_fast／tessdata_bestの上流はApache-2.0。ONNX RuntimeはMIT。
  OpenCV本体はApache-2.0で、配布ホイールの第三者コンポーネントには各自の条件がある。
  PyMuPDFはAGPL-3.0または商用ライセンス。今回は既存環境と同版を隔離環境で使用した。
- RapidLaTeXOCR 0.0.9はPyPIメタデータがApache-2.0、ホイール同梱LICENSEと上流
  リポジトリがMIT。ONNX重みは上流の `v0.0.0` リリースでハッシュを固定した。
  モデルに個別適用される再配布条件は確認できていないため、重みはリポジトリに含めない。
  RapidLaTeXOCRはNumPy 1系と `opencv-python` を要求し、インポート時に使う
  `requests` が宣言されていないため別途固定した。互換性のため採用した旧版の
  OpenCV・NumPyは、実資料段階で更新経路を評価する。
- OCRのラベルやLaTeX出力は原典データとして扱う。OCR出力のスクリプト実行、
  自動出典認定、根拠照合を省いた問題化は行わない。所有資料が提供されたら、
  紙面・解像度の異なる小標本で日本語文字誤り率、数式完全一致率、領域の取りこぼし、
  確認工数を測ってから導入範囲を決める。

## 証跡

- [依存ロック](../../tools/ocr/requirements.lock)・[モデルロック](../../tools/ocr/models.lock.json)
- [環境測定](environment.log)・[クリーン構築](install.log)
- [鮮明版の実行ログ](smoke-clean.log)・[劣化版の実行ログ](smoke-degraded.log)
- [PyPI照会](pypi-advisories.log)・[GitHub Advisory照会](github-advisories.log)
- [既存82件の回帰ログ](phase0-regression.log)

実資料の検証結果と次回手順は [画像型PDFの実資料パイロット](real-pilot.md) に記録した。
