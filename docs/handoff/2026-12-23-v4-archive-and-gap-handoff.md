# Dot 引き継ぎ文書（非公開GitHub教材集約・欠落51大問復活準備）

作成日: 2026-12-23 UTC
対象リポジトリ: `TAKITAKIJUJU/denken3-mock-generator`（API確認済み: `isPrivate: true`, `visibility: "PRIVATE"`）
起点ブランチ / SHA: `v2.5/engine-foundation` @ `6ccb6cb4cced9b91a6f0b36f6c7983a391e147d7`
作業ブランチ: `v4/archive-and-gap-prep`
P0コミット SHA: `0e4226f`（`AGENTS.md`, `docs/design/v4-requirements.md` 更新）

> [!IMPORTANT]
> 本作業では **本番反映、D1・R2への書き込み、作問エンジン本体の改修、新機能追加、過去の監査記録の改変は一切行っていません。**
> Dotの既存STEP 1修復成果（105回・1,428大問、復元候補718件・作成済み558件・残り160件）の再作成は禁止です。再開時は最新のチェックポイント（第6弾バックアップ `denken3-past-recovery-20261223-06.zip`）を優先してください。

## 1. 教材データの保存先・件数・整合性

すべて `data/` 配下に集約済み。詳細・個別ファイル一覧・SHA-256は [data/README.md](../../data/README.md) と [data/SHA256SUMS.txt](../../data/SHA256SUMS.txt) を参照。

- `data/past_exams/`（元: `power-theory-r4.zip`, Drive ID `18WVuElUH4EZ894KDMi7yHmDvbeCc6mkx`）
  - `power.jsonl.gz`: 電力 563行
  - `theory.jsonl.gz`: 理論 598行
  - `law.jsonl.gz`: 法規 329行
  - `coverage_summary.json` / `missing_or_flagged.json`（1,741件）
- `data/explanations_3subj/`（元: Driveフォルダ `1MY6U67sFgrIO0ZDp-aWVZPjMgChrxxZU`）
  - 計550大問の既存解説・MathML・SVG（理論306、電力153、法規91大問/158小問、法規数式辞書1,862件、法規SVG 73件、`assets_manifest.json.gz`）
- `data/inventory/`（元: `denken3-past-recovery-20261223-06.zip` および内包 `inventory/raw-owner.zip`）
  - `active-records.json`（105回）、`drive-records.json`（105回）、`retained-records.json`（27件）、`id-reconciliation.json`、`combined-r2-ledger.json`（158オブジェクト）
  - `all31-reviewed.json`（105回候補）、`holds-reviewed.json`（10件）、`holds31extra-reviewed.json`（2件）、`raw-owner-summary.json`
- `data/analysis/missing_51_classification.json`
  - 欠落51大問の機械的突合・分類台帳

## 2. 元JSONL・holds系資料の取得状況

| 資料 | 状況 | 所在 |
| --- | --- | --- |
| `data/past_exams/{theory,power,law}.jsonl` | **取得済み**（`.gz` 化して収録） | `power-theory-r4.zip` (`18WVuElUH4EZ894KDMi7yHmDvbeCc6mkx`) |
| `coverage_summary.json` / `missing_or_flagged.json` | **取得済み** | 同上 |
| `holds-reviewed.json` / `holds31extra-reviewed.json` | **取得済み** | `denken3-past-recovery-20261223-06.zip` 内 `inventory/raw-owner.zip` |
| `all31-reviewed.json` | **取得済み** | 同上 |
| `inventory/active-records.json` / `drive-records.json` / `retained-records.json` / `id-reconciliation.json` | **取得済み** | `denken3-past-recovery-20261223-06.zip` |
| `import_3subj` 7ファイル（解説・MathML・SVG） | **取得済み** | Driveフォルダ `1MY6U67sFgrIO0ZDp-aWVZPjMgChrxxZU` |
| 分野別PDF 22個（理論9・電力9・法規4） | **所在確認のみ（補助原典・Git未収録）** | Drive保持 |
| `v25-theory-power-corpus-replay-private-20261219.zip` | **確認済み（Git未収録）** | Drive (`1TbMoHykeK0sTpzTssphI0h9BM4nSnrm4`) |

## 3. 欠落51大問の検証・分類結果

`active-records.json`（全105回）とGemini報告の欠落51大問座標を機械的に再照合した結果、**51/51 完全一致（差分0件）** しました（1996〜2002年度は旧制度：理論13問・電力12問として照合。法規1996〜2007年度はB問題抜粋として対象外）。

- **A（解説不一致・曖昧・複数・保留）**: 8件
- **A+C（保留＋別年度に同一本文候補）**: 2件（理論2004問16 ↔ 理論2024下問15）
- **B（座標重複・年度/期タグ不整合）**: 26件（大半は2022〜2025上の `first`/`second` 逆転または `unknown`）
- **B+C（重複＋同一本文候補）**: 1件（電力2014問8）
- **D（既存JSONLに不在・公式原典から追加転記が必要）**: 14件
- **U（原因未確認）**: 0件

※ 全明細は [data/analysis/missing_51_classification.json](../../data/analysis/missing_51_classification.json) を参照。

## 4. STEP 1 での利用方法

1. 既存チェックポイント（第6弾バックアップ）の残り160件を継続修復する。既存成果の再作成は不要。
2. 座標・正答・配点・解説参照・SVG・MathMLの確認には `data/past_exams/*.jsonl.gz` と `data/explanations_3subj/*.gz` をローカルから直接参照できる（検索例は `data/README.md`）。
3. `inventory/retained-records.json` と `inventory/id-reconciliation.json` で旧版互換・ID対応を照合する。

## 5. STEP 1.5 での欠落51大問の差分補完方法

1. **A / A+C（10件）**: `holds-reviewed.json` / `holds31extra-reviewed.json` の理由（`METI`, `hold`, `multi`, `mismatch`）を確認し、解説の不備と問題本体を分離して取り込む（必要時のみ `tools/owner_past.py` の除外経路を調整。今回は未変更）。
2. **B / B+C（27件）**: `power-theory-r4.zip` 由来JSONLの `period` タグ（`first`/`second`/`unknown`）と公式原典・PDF座標を突き合わせ、重複除外や期タグ誤りを解消する。
3. **D（14件）**: 既存JSONLに不在のため、公式原典または分野別PDF（補助原典）から対象14問のみ差分転記する。
4. **C候補（再出題）**: 公式原典照合前には確定扱いにせず、完全一致を確認できた場合のみ再利用する。
5. 理論2017年度（問14・17欠落により選択B無効）など、選択群や満点に影響する回を優先して検証する。

## 6. 未確認事項

- `B` 分類された2022〜2025上の25件について、個別の実PDFページとの目視・OCR照合は未実施（機械的に `period` タグのズレを検出した段階）。
- `C` 候補（理論2004問16↔2024下問15、電力2014問8）の公式原典との完全一致確認は未実施。
- 欠落51大問の実際の補完、テスト再実行、本番・D1・R2反映は本タスク対象外。
- `data/past_exams/*.jsonl.gz` と `data/inventory/active-records.json` の間の個別フィールド差分（`revision`、`source_pages` など）の全件監査は未実施。
