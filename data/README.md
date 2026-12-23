# 非公開GitHub 教材データ・台帳アーカイブ (`data/`)

本ディレクトリは、非公開（`PRIVATE`）を確認した `TAKITAKIJUJU/denken3-mock-generator` リポジトリ（`v4/archive-and-gap-prep` ブランチ）に集約した構造化教材データと棚卸し台帳です。

- **認証情報・PIN・秘密鍵・成績履歴・巨大PDF/ZIPは含めていません。**
- 原典PDF・巨大バックアップZIPは Google Drive、本番配信オブジェクトは Cloudflare R2 に維持します。
- 収録ファイルの整合性は [SHA256SUMS.txt](SHA256SUMS.txt) で検証できます。

## 区分とディレクトリ構成

| パス | 区分 | 由来 (Drive) | 内容 |
| --- | --- | --- | --- |
| `past_exams/power.jsonl.gz` | 原本（抽出JSONL） | `power-theory-r4.zip` (`18WVuElUH4EZ894KDMi7yHmDvbeCc6mkx`) | 電力 563行（元SHA `9a99f83b1b658dee...`） |
| `past_exams/theory.jsonl.gz` | 原本（抽出JSONL） | 同上 | 理論 598行（元SHA `a5a5657219a2a3dc...`） |
| `past_exams/law.jsonl.gz` | 原本（抽出JSONL） | 同上 | 法規 329行（元SHA `69270c1c858e31a5...`） |
| `past_exams/coverage_summary.json` | 集計メタ | 同上 | 3科目カバレッジ集計 |
| `past_exams/missing_or_flagged.json` | 監査フラグ | 同上 | 1,741件の欠損・フラグ記録 |
| `explanations_3subj/manifest.json` | 解説・図表マニフェスト | 3科目統合インポートフォルダ (`1MY6U67sFgrIO0ZDp-aWVZPjMgChrxxZU`) | 計550大問の概要・SHA |
| `explanations_3subj/theory_explanations.json.gz` | 既存解説（MathML含） | 同上 | 理論 306大問 |
| `explanations_3subj/power_explanations.json.gz` | 既存解説（MathML含） | 同上 | 電力 153大問 |
| `explanations_3subj/law_explanations.json.gz` | 既存解説 | 同上 | 法規 91大問 / 158小問 |
| `explanations_3subj/law_rendered_math.json.gz` | 数式辞書 | 同上 | 法規数式 1,862件 |
| `explanations_3subj/law_svg_figures.json.gz` | SVG図辞書 | 同上 | 法規SVG 73件 |
| `explanations_3subj/assets_manifest.json.gz` | 図表マニフェスト | 同上 | ラスター画像を除いた図表台帳 |
| `inventory/active-records.json` | 現行配信版棚卸し | 第6弾バックアップ (`1tAp_cwSZdmFvVi3uC1UHY3UX05Ir3k8k`) | 105回（`numbers` / `slots`） |
| `inventory/drive-records.json` | Drive棚卸し | 同上 | 105回 |
| `inventory/retained-records.json` | 互換維持（旧版） | 同上 | 27件 |
| `inventory/id-reconciliation.json` | ID突合台帳 | 同上 | batch1 / source ID 対応 |
| `inventory/combined-r2-ledger.json` | R2棚卸し台帳 | 同上 | 158オブジェクト（`h`, `k`, `bytes`, `ok`） |
| `inventory/all31-reviewed.json` | 修復候補 | `backup_06` 内 `inventory/raw-owner.zip` | 法規現行法レビュー後105回候補 |
| `inventory/holds-reviewed.json` | 保留座標台帳 | 同上 | 近年保留10件（`multi`, `mismatch`, `duplicate`, `hold`, `METI`） |
| `inventory/holds31extra-reviewed.json` | 保留座標台帳 | 同上 | 旧年度保留2件（理論1999問11, 理論2004問16） |
| `inventory/raw-owner-summary.json` | サマリー | 同上 | 104→105回差分集計 |
| `analysis/missing_51_classification.json` | 欠落51大問分類台帳 | 機械照合スクリプト生成 | 51/51完全一致確認済みの A/B/C/D/U 分類 |

## 問題ID検索・読み込み例（Python）

```python
import gzip, json
from pathlib import Path

def find_question(subject: str, year: int, period: str, question_no: int):
    path = Path("data/past_exams") / f"{subject}.jsonl.gz"
    hits = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if (row.get("year") == year and row.get("question_no") == question_no
                    and (period is None or row.get("period") == period)):
                hits.append(row)
    return hits
```

## 補助原典（Drive保持・Git未収録）

- 分野別PDF 22個（理論9分野、電力9分野、法規4分野）：図表・文字欠損時の参照用。全面再抽出・全問題再作成は禁止。
- `Gemini_理論過去問476大問_照合用.txt`（Drive ID: `14ZjQVNCwk2H9Aw1asBUuU5JwDnaPr5E_`）
- `v25-theory-power-corpus-replay-private-20261219.zip`（Drive ID: `1TbMoHykeK0sTpzTssphI0h9BM4nSnrm4`）：理論35回・電力35回の読み取り専用比較入力（`snapshot/` 66回 gzip + `recompiled/` 4回 JSON）。
- `denken3-past-recovery-20261223-06.zip`（Drive ID: `1tAp_cwSZdmFvVi3uC1UHY3UX05Ir3k8k`）：STEP 1 修復チェックポイント（既存成果・再作成禁止）。

## 注意事項

- 欠落補完前のデータを完全な統計母集団として扱わないこと。
- 年度別出題履歴と重複を除いた固有問題数を区別すること。
- 再出題の完全一致（`C` 候補）は、公式原典照合前には確定扱いにしないこと。
