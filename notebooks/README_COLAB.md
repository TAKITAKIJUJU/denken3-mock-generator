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
- **NB02**（`lcapy` 必須）：Python 3.13 等ではセル2が `uv` で独立 CPython 3.12 venv（`/content/py312-v25`）を自動構築し、その中で `prepare_v25_lcapy.py`＋ロック済み全11依存を導入して全監査を Python 3.12 で実行します。
- **NB03**（L4 GPU 推論）：メインカーネル（`torch` / `sentence-transformers` / `faiss-cpu`）では `prepare_v25_lcapy.py` を呼ばずネイティブGPU環境を保持。Python 3.13 等では公開合成校正プールの生成のみ `uv` の独立 CPython 3.12 venv へ隔離委任します。
- いずれのノートも、`manifest.json` の `runtime` 欄に `kernel_python` と実際の実行側 Python（`executor_python` または `pool_generator_python`）および依存バージョンを記録します。

---

## 2. ノートブック一覧・推奨ランタイム・CU予算配分（合計200 CU枠）

| 順 | ノートブック | 推奨ランタイム | CU上限 | 出力ファイル（Drive出力先サブフォルダ内） |
|---|---|---|---:|---|
| 1 | `notebooks/01_natural_mock_optimization.ipynb` | **CPU ハイメモリ**（8vCPU / 51GB） | 60 CU（5回編成サブ実験は最大15 CU） | `solver_tuning_3forms.json`, `natural_mock_weights_theory.json`, `natural_mock_weights_power.json`, `structural_band_comparison.csv` |
| 2 | `notebooks/02_calculation_2way_audit.ipynb` | **CPU ハイメモリ**（8vCPU / 51GB） | 70 CU | `calc_audit_report.json`, `golden_param_ranges.json`, `distractor_rules_tuned.json` |
| 3 | `notebooks/03_semantic_diversity_audit.ipynb` | **L4 GPU**（12vCPU / 53GB / VRAM 22.5GB） | 50 CU | `semantic_audit_summary.json`, `diversity_thresholds.json` |
| 予備 | 残量枠（`retest`／再検証用） | 各ノートと同じ | 20 CU | 各ノートの `retest/` サブフォルダ |

※ 各ノートは共通して `manifest.json` と `checkpoint_state.json` も出力します。

---

## 3. スマホのWebブラウザからの1タップ実行手順

1. スマホのブラウザで [Google Colab](https://colab.research.google.com/) を開く。
2. メニューから **「ファイル」→「ノートブックを開く」→「GitHub」タブ** を選択。
3. リポジトリ `TAKITAKIJUJU/denken3-mock-generator`、ブランチ **`v2.5/engine-foundation`** を選び、`notebooks/01_...`（または `02` / `03`）をタップして開く。
4. 右上メニュー（または **「ランタイム」→「ランタイムのタイプを変更」**）で上表の推奨ランタイムを選択して保存。
   - 01 / 02：**CPU**＋**ハイメモリ** ON
   - 03：**L4 GPU**（ハイメモリ）
5. セル1のフォームで `EXECUTION_MODE` を選ぶ（初回は **`smoke`** で数分の疎通確認 → 問題なければ **`full`** → 最終確認で **`retest`**）。
   - `AUTO_UNASSIGN_RUNTIME` は既定 **ON（`True`）** のままにしてください（完了時に自動でランタイムを切断しCU浪費を防止します）。
6. **「ランタイム」→「すべてのセルを実行」** を1タップ。Google Drive マウント確認が出たら許可する。
7. **途中切断・チャンク一時停止時の再開**：各ノートは15〜20分ごとに `checkpoint_state.json` を一時ファイル経由でアトミック保存します。スマホがスリープ・切断された場合は、同じノートを再度開いて **そのまま「すべてのセルを実行」** を押すだけで、完了済みタスクを重複集計せずに再開位置（`resume_cursor`）から自動再開します（やり直す場合のみ `RESET_CHECKPOINT = True`）。

---

## 4. 6種類の設定JSONの出力先（Google Drive）

既定の出力ルート：`/content/drive/MyDrive/denken3_v4_colab_outputs/`

```text
/content/drive/MyDrive/denken3_v4_colab_outputs/
├── nb01_natural_mock_optimization/<smoke|full|retest>/
│   ├── manifest.json
│   ├── checkpoint_state.json
│   ├── solver_tuning_3forms.json          # 設定JSON ①
│   ├── natural_mock_weights_theory.json   # 設定JSON ②
│   ├── natural_mock_weights_power.json    # 設定JSON ③
│   └── structural_band_comparison.csv
├── nb02_calculation_2way_audit/<smoke|full|retest>/
│   ├── manifest.json
│   ├── checkpoint_state.json
│   ├── calc_audit_report.json
│   ├── golden_param_ranges.json           # 設定JSON ④
│   └── distractor_rules_tuned.json        # 設定JSON ⑤
└── nb03_semantic_diversity_audit/<smoke|full|retest>/
    ├── manifest.json
    ├── checkpoint_state.json
    ├── semantic_audit_summary.json
    └── diversity_thresholds.json          # 設定JSON ⑥
```

---

## 5. セキュリティ・不変条件チェック

- **通信遮断**：セル2（依存導入・NB03公開モデルローカルDL）完了後、セル3で `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1` / `CLOUDFLARE_CF_FETCH_ENABLED=false` と外部ソケット遮断ガードを有効化し、セルフテスト通過後にのみ私有データを読み込みます。
- **私有データ保護**：非公開の問題文・選択肢・正答・解説・市販模試由来データ、および私有データを含む埋め込みベクトル／一時キャッシュは出力フォルダ・ログ・公開Gitへ一切出力されません（NB03では `.npy`/`.faiss`/`.pt` 等の非混入を最終アサーションで検証）。
- **意図的HOLD維持**：電子回路 `opamp_noninv:iin` の `HOLD:2WAY_ZERO_INPUT_ROUTE` は NB02 の独立監査で全件保護・HOLD漏れ0を検証します。
- **非自動適用**：6種類の設定JSONにはすべて `"auto_apply_prohibited": true` と `"requires_independent_audit_by": "12/23 Codex"` を刻印します。
