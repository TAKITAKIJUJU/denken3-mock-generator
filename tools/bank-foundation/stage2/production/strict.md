# P0-B / 非公開審査前処理の厳格モード

**正式承認には使わない。** 上限は `pending_review`、`admission=HOLD`、`Receipt.may_approve=False`。本番の審査署名、公開許諾、採点、D1、R2へ接続しない。例はすべて合成・信頼済みのローカル処理。P0-Aの隔離が必須の作業では別途その能力を確認し、未確認時は実行しない。

## 明示的な選択

新規の厳格処理は外部で管理する `ir.StrictPolicy`（v2補足IR）、または [`ir.StrictPolicyV2`](math-ir.md)（v3補足IR専用・契約ピン追加）を **全段** に指定する。実行例は `test_strict_evidence.py`。非共有の台帳・CASを使用し、旧バッチとはキューを分ける。

```python
job = receive(ledger, store, draft_json, descriptor_json, packet, rules_json,
              checks, env_sha, strict=policy)
lease = ledger.claim()
# 専用キューで lease が取得でき、lease.job == job の場合に続行
receipt = process(ledger, store, lease, checks, env_sha, strict=policy)
# pending_review に限り spec と証跡ハッシュを台帳・CASの外にも私有保存
result = cached(ledger, store, lease.spec, strict=policy, checks=checks,
                environment=env_sha, receipt_sha256=receipt.evidence_sha256)
```

- `policy` は信頼済みの別管理入力。現在の指定版・現在の検証器設定・保管済みの証跡ハッシュを使う。CASや再開対象レコードから期待値を逆算しない。外部ピン紛失時は再利用しない。
- ルール版は外部管理の版名とルールの正規化SHAの組。記述子・補足IR・ルールは `sha(canonical(...))`、候補は原バイトSHA。検証器は `sha(canonical([checks[r].engine for r in ROLES]))` で6役全てを固定。環境SHAはロックと実行設定から外部で固定する。検証器の実コード・設定が変われば宣言SHA・版を必ず更新する。組込契約は台帳・隔離ランナー等のファイルSHAも照合。基準日は原典ありなら原典日欄（法規は規則と一致）、ほかは当該法令基準日、非該当のみ明示null。時刻はUTC Unix秒、全証拠に共通の最も厳しい有効期間 `[valid_from,expires_at)` を指定。期限未確認は受け付けない。
- purposeごとに `seal_claim` が必要。ルールSHAおよび基準日の省略不可（非該当は保存表現でnull）。事実スパンは専用 `fact_source` とする。生データの用途横断再利用・既存封筒の入れ子・参照交換を拒否する。版・用途・対象を外部ポリシー→補足IR→用途別請求・内容で束縛し、ポリシー自体のSHAもジョブIDの一部。自己参照を避け、出力は確定済みジョブIDに結び付ける。
- 処理前後およびキャッシュで私有内容と版を読み戻す。最終書込みトランザクションでリースと有効期限を再確認。失効や証拠不足は拒否またはhold。互換経路の `Ledger.cached` は厳格ジョブを返さず、旧 `run_batch` では厳格ジョブを処理せずholdにする。汎用台帳を単独で審査根拠にしてはならない。
- 既定のstrict省略、および旧 `require_claims=True` は互換専用。旧データを削除・一括再seal・自動昇格しない。未型付け・旧版は要再確認。原資料と版を再点検し別ジョブで厳格受領する。コードが変わった旧キャッシュは再利用対象外。
- SHAは整合性のみ。真正性、独立性、実行者が正しいピンを供給したこと、自然文の意味・正答・法令・権利は未証明。自己seal、合成PASS、ローカルDBの操作では証明できない。独立署名・専門審査は後続工程。

```sh
python -B -m unittest -v stage2.production.test_strict_evidence
python -B -m stage2.production.ir | python -B -m json.tool | cmp - stage2/production/production.schema.json
```
