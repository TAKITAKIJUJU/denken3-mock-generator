# Google Colab（200 CU）スマホ1タップ実行ガイド

起点固定コミットSHA：`bcb68debcda3797858cf4e0ec60c865d1ea6d38a`（ブランチ `v2.5/engine-foundation`）

Miniflare・Chromium E2E回帰はローカル／CIで実施し、Colab には委任しません。出力される6種類の設定JSONは**本番・エンジンへ自動適用せず**、12/23 Codex による独立監査と未使用シード再試験を経て採用します。

---

## 1. 事前準備（Google Drive への実データ配置）

Google Drive のマイドライブ直下にフォルダ `denken3_v4_private` を作成し、非公開の実データ照合パック1ファイルをそのまま配置してください（展開不要・共有設定は「非公開」のまま絶対に触らないこと）。

- 配置パス：`/content/drive/MyDrive/denken3_v4_private/v25-theory-power-corpus-replay-private-20261219.zip`
- 必須SHA-256：`4e2cbeb3739915e265b72a3b0262bce27216be1d1730fb5899089a3c7b8c5ed6`

※ 各ノートのセル2が上記SHA-256とコード固定SHA（`bcb68debcda3797858cf4e0ec60c865d1ea6d38a`）および必須ライブラリバージョンを厳密検証し、不一致時は即停止（Fail-Closed）します。

### Python 3.12 / 3.13 ランタイム両対応について（重要）
Google Colab の現行標準ランタイム（2026.10 / 最新）が Python 3.13 等であっても、そのまま「すべてのセルを実行」1タップで動作します（エンジン固定SHA本体は不変更）。
- **NB01**（`lcapy` 不使用）：`tools/prepare_v25_lcapy.py` の呼び出しを完全撤去済み。Python 3.13 等ではセル2が `uv` で独立 CPython 3.12 venv（`/content/py312-v25`）を自動構築し、必要7パッケージ（`ortools`, `sympy`, `pint`, `rapidfuzz`, `numpy`, `scipy`, `pandas`）のみで実行します。
- **NB02**（`lcapy` 必須）：Python 3.13 等ではセル2が `uv` で独立 CPython 3.12 venv（`/content/py312-v25`）を自動構築し、その中で `prepare_v25_lcapy.py`＋ロック済み全11依存を導入して全監査を Python 3.12 で実行します（最大4並列リサイクル＋1ルート単位保存）。
- **NB03**（L4 GPU 推論）：メインカーネル（`torch` / `sentence-transformers` / `faiss-cpu`）では `prepare_v25_lcapy.py` を呼ばずネイティブGPU環境を保持。Python 3.13 等では公開合成校正プールの生成のみ `uv` の独立 CPython 3.12 venv へ隔離委任します。
- **NB04 / NB05**（A100 40GB ローカルLLM / VLM）：メインカーネルの CUDA `torch` / `transformers` を保持したまま、Python 3.13 等では3モード問題・SVG生成のみ `uv` の独立 CPython 3.12 venv へ隔離委任します。NB04 は AWQ / `gptqmodel` 非依存（`transformers` + `accelerate` + `bitsandbytes` のみ）で、Phase 1 事前チェックにより VRAM ≧ 35GB かつ `bitsandbytes` 可なら `Qwen/Qwen2.5-32B-Instruct`（4bit NF4）、VRAM ≧ 16GB かつ可なら `Qwen/Qwen2.5-14B-Instruct`（4bit NF4）、不可時は純粋 `torch.bfloat16` の `Qwen/Qwen2.5-7B-Instruct` を自動選定します。
- **NB06**（A100 40GB 公式PDF VLM救済）：`lcapy` 不使用（`annual_pdf_validator`＋`pymupdf`＋純粋 `torch.bfloat16` の `Qwen/Qwen2.5-VL-7B-Instruct` のみで動作）。
- いずれのノートも、`manifest.json` の `runtime` 欄に `kernel_python` と実際の実行側 Python および依存バージョンを記録します。

### NB06 専用の事前準備（公式過去問PDF配置）
NB06（`06_official_pdf_vlm_hold_rescue.ipynb`）は、プライベートZIP内のPDF、または Google Drive の下記フォルダ内の試験センター公式PDF（理論 `*_q01.pdf`・電力 `*_q02.pdf`、共有設定は「非公開」のまま）を自動検出します。未配置の場合は VLM ダウンロード前に明確なガイドを表示して Fail-Closed 終了します。
- 配置先フォルダ：`/content/drive/MyDrive/denken3_v4_private/official_pdfs/`
- 公式索引：https://www.shiken.or.jp/chief/third/qa/

---

## 2. ノートブック一覧・推奨ランタイム・Colab直リンク

### 基本最適化・監査（NB01〜NB03：合計200 CU枠）

| 順 | ノートブック | 推奨ランタイム | CU上限 | 出力ファイル（Drive出力先サブフォルダ内） |
|---|---|---|---:|---|
| 1 | `notebooks/01_natural_mock_optimization.ipynb` | **CPU ハイメモリ**（8vCPU / 51GB） | 60 CU（5回編成サブ実験は最大15 CU） | `solver_tuning_3forms.json`, `natural_mock_weights_theory.json`, `natural_mock_weights_power.json`, `structural_band_comparison.csv` |
| 2 | `notebooks/02_calculation_2way_audit.ipynb` | **CPU ハイメモリ**（8vCPU / 51GB） | 70 CU | `calc_audit_report.json`, `golden_param_ranges.json`, `distractor_rules_tuned.json` |
| 3 | `notebooks/03_semantic_diversity_audit.ipynb` | **L4 GPU**（12vCPU / 53GB / VRAM 22.5GB） | 50 CU | `semantic_audit_summary.json`, `diversity_thresholds.json` |
| 予備 | 残量枠（`retest`／再検証用） | 各ノートと同じ | 20 CU | 各ノートの `retest/` サブフォルダ |

### A100 40GB 3モード品質向上監査（NB04〜NB06：過去問そのまま以外の3モード対象）

| 順 | ノートブック | 推奨ランタイム | 対象3モード（理論・電力） | 出力ファイル（Drive出力先サブフォルダ内） |
|---|---|---|---|---|
| 4 | `notebooks/04_llm_2way_blind_solve_audit.ipynb` | **A100 GPU（40GB）** | 年度別過去問改変模試・自然再現模試・分野別演習（計算分野特化） | `llm_audit_report.json` |
| 5 | `notebooks/05_svg_mobile_vlm_visual_audit.ipynb` | **A100 GPU（40GB）** | 上記3モードの全自動生成SVG（AQUOS R6縦360px白背景） | `svg_vlm_audit_report.json` |
| 6 | `notebooks/06_official_pdf_vlm_hold_rescue.ipynb` | **A100 GPU（40GB）** | 年度別過去問改変模試（公式PDF 8軸HOLDページ救済） | `pdf_hold_rescue_candidates.json` |

**Colab 直リンク（ブランチ `v2.5/engine-foundation`）**：
- NB04：https://colab.research.google.com/github/TAKITAKIJUJU/denken3-mock-generator/blob/v2.5/engine-foundation/notebooks/04_llm_2way_blind_solve_audit.ipynb
- NB05：https://colab.research.google.com/github/TAKITAKIJUJU/denken3-mock-generator/blob/v2.5/engine-foundation/notebooks/05_svg_mobile_vlm_visual_audit.ipynb
- NB06：https://colab.research.google.com/github/TAKITAKIJUJU/denken3-mock-generator/blob/v2.5/engine-foundation/notebooks/06_official_pdf_vlm_hold_rescue.ipynb

※ 各ノートは共通して `manifest.json` と `checkpoint_state.json` も出力します。

---

## 3. スマホのWebブラウザからの1タップ実行手順

1. スマホのブラウザで上記 Colab 直リンクを開くか、[Google Colab](https://colab.research.google.com/) の **「ファイル」→「ノートブックを開く」→「GitHub」タブ** から `TAKITAKIJUJU/denken3-mock-generator`・ブランチ **`v2.5/engine-foundation`** の対象 `.ipynb` を開く。
2. 右上メニュー（または **「ランタイム」→「ランタイムのタイプを変更」**）で推奨ランタイムを選択して保存。
   - 01 / 02：**CPU**＋**ハイメモリ** ON
   - 03：**L4 GPU**（ハイメモリ）
   - 04 / 05 / 06：**A100 GPU（40GB）**（ハイメモリ）
3. セル1のフォームで `EXECUTION_MODE` を選ぶ（初回は **`smoke`** で数分の疎通確認 → 問題なければ **`full`**）。
   - `AUTO_UNASSIGN_RUNTIME` は既定 **ON（`True`）** のままにしてください（チャンク終了・完了時に自動でランタイムを切断しCU浪費を防止します）。
4. **「ランタイム」→「すべてのセルを実行」** を1タップ。Google Drive マウント確認が出たら許可する。
5. **途中切断・チャンク一時停止時の再開**：NB02・NB04〜NB06 は **1ルート／1件完了ごと** に `checkpoint_state.json` を一時ファイル経由でアトミック保存し、経過秒・RSS・VRAM を `flush=True` 出力します。切断・16分チャンク停止時は、同じノートを開いて **そのまま「すべてのセルを実行」** を押すだけで重複集計ゼロで自動再開します（やり直す場合のみ `RESET_CHECKPOINT = True`）。

---

## 4. 出力先一覧（Google Drive）

既定の出力ルート：`/content/drive/MyDrive/denken3_v4_colab_outputs/`

```text
/content/drive/MyDrive/denken3_v4_colab_outputs/
├── nb01_natural_mock_optimization/<smoke|full|retest>/
│   ├── manifest.json / checkpoint_state.json
│   ├── solver_tuning_3forms.json          # 設定JSON ①
│   ├── natural_mock_weights_theory.json   # 設定JSON ②
│   ├── natural_mock_weights_power.json    # 設定JSON ③
│   └── structural_band_comparison.csv
├── nb02_calculation_2way_audit/<smoke|full|retest>/
│   ├── manifest.json / checkpoint_state.json
│   ├── calc_audit_report.json
│   ├── golden_param_ranges.json           # 設定JSON ④
│   └── distractor_rules_tuned.json        # 設定JSON ⑤
├── nb03_semantic_diversity_audit/<smoke|full|retest>/
│   ├── manifest.json / checkpoint_state.json
│   ├── semantic_audit_summary.json
│   └── diversity_thresholds.json          # 設定JSON ⑥
├── nb04_llm_2way_blind_solve_audit/<smoke|full>/
│   ├── manifest.json / checkpoint_state.json
│   └── llm_audit_report.json              # ID・スコア・欠陥タグのみ
├── nb05_svg_mobile_vlm_visual_audit/<smoke|full>/
│   ├── manifest.json / checkpoint_state.json
│   └── svg_vlm_audit_report.json          # ID・異常フラグ・検出カテゴリのみ
└── nb06_official_pdf_vlm_hold_rescue/<smoke|full>/
    ├── manifest.json / checkpoint_state.json
    └── pdf_hold_rescue_candidates.json    # ID・8軸構造メタ・記号LaTeXのみ
```

---

## 5. セキュリティ・不変条件チェック

- **通信遮断**：セル2（依存導入・公開モデルローカルDL）完了後、セル3で `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1` / `CLOUDFLARE_CF_FETCH_ENABLED=false` と外部ソケット遮断ガードを有効化し、セルフテスト通過後にのみプライベートデータを読み込みます（100%ローカル推論）。
- **私有データ・著作権保護**：非公開の問題文・選択肢・正答・解説・市販模試由来データ、著作権のある公式PDF原典問題文の丸写し、埋め込みベクトル、および `/tmp` の一時レンダリングPNG/PDFキャッシュは出力フォルダ・ログ・公開Gitへ一切残しません（NB03/NB05/NB06 では禁止拡張子の非混入を最終アサーションで検証）。
- **意図的HOLD維持**：電子回路 `opamp_noninv:iin` の `HOLD:2WAY_ZERO_INPUT_ROUTE` は NB02・NB04 で保護維持を検証します。
- **非自動適用**：全出力JSONには `"approval_status": "PROPOSED_FOR_INDEPENDENT_AUDIT"`・`"auto_apply_prohibited": true`・`"requires_independent_audit_by"`（NB04〜NB06は `"Codex"`）を刻印し、自動適用を禁止します。
