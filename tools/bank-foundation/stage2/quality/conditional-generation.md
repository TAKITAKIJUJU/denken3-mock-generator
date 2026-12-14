# A2 / 生成能力の局所的な条件付き昇格

`capabilities.validate`、`ingest`、`readback` のキーワード専用引数
`registrations={scope_key(row): GenerationRegistration(...)}` は信頼側だけの入力。
既定は空で、CLI、候補の自己申告、検証器のPASS、自己seal、旧コールバックでは代替できない。
経路 × 科目 × 具体的な分野 × generation ごとに既存の append-only v1 と版管理を使う。
登録は発行しない。3経路とも実行は従来どおり UNSUPPORTED。pipeline.ENABLED を変更していない。
正式承認・配信・実行権限とは無関係で admission は常に HOLD。

19日以降、実装と独立審査証跡が揃った範囲のみ、信頼側で現在の実装コード・ロック・検証器の
SHA-256、実装者と異なる審査者、有効期間（UTC秒、開始含む・終端除外）、審査が認めた証跡区分と
独立入手した審査記録のSHA-256を指定。登録の有効性、実装の存在、審査者の独立性と真正性、
検証内容・適用範囲は別途確認が必須。候補からの逆算や自動登録は禁止。
ハッシュ一致は改変確認に限り、署名・専門評価を代替しない。

- `prototype`: synthetic_fixture / synthetic_only の合成確認に限る。
- `verified`: offline_reviewed_evidence / offline_candidate_review の実教材独立審査が別途必要。今回該当なし。
- 既存行の `evidence_sha256` は先頭を独立審査記録、後続を1件以上の証拠本体とする。
  `generation-review/1` の正規化形式は `_confirmed` と合成例 `test_conditional_generation.fixture` 参照。
  記録には自己ハッシュを除く行全体（用途、対象、revision、証跡ハッシュ込み）を束縛。
  `read(sha256)` で現在の各内容をバイト再取得して照合し、登録失効や欠損なら読出時にHOLD。
  判断には effective_state と applicability のみ利用。旧行を再sealしない。

確認コマンド（tools/bank-foundation から）：

    python -B -m unittest -v stage2.quality.test_conditional_generation stage2.quality.test_capabilities_and_harness.CapabilityAndHarnessTests.test_capability_anti_inflation_guards stage2.quality.test_capabilities_and_harness.CapabilityAndHarnessTests.test_capability_revisions_shared_sqlite_and_missing_evidence_hold stage2.production.test_production.Production.test_unsupported_routes_never_execute

Python 3.12.16 / Linux x86_64: 合成5件と既存3件 PASS、skip 0。実教材verified、署名の真正性、実装接続は未実証。
