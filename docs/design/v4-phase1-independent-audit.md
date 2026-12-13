# 工程1 独立監査

対象 TAKITAKIJUJU/denken3-mock-generator、監査ブランチ `job/v4-phase1-audit`。監査開始時点は未判定。
起点 `10c636d99f103b279ff3ae2952194391ce7fbeb2` → Codex `c4e9ec2f547aa9c1bd0bcf11260bf1dc507b78b2` → Antigravity `db4410ea7a4df202bb9bde20333ae7d2d31baaf7`。
git ls-remote、merge-base、rev-list --left-right --count で共通祖先 c4e9ec2、0/4、15ファイル差を確認。cb011ba 以降は進捗台帳のみ。main は 9658c2a。対象に .github/workflows なし。
旧ツリーの theory/release.py、test_theory.py、test_session_ledger.py の未コミット72行は元の場所に保全。承認と移行は後任実装と重複するため一括移植せず、別 worktree を clean で開始した。旧試験結果は合否に使用しない。
AGENTS、v4正本・台帳、正式原本全文（SHA-256 5ad4dbf6125e7dc371cfce9475fa47ccfc804c9dbee286f91091c9a56097719b）、v3.1・優先訂正、運用・監査・復元記録とREADMEを照合。旧4科目・年数・Access前提はv4を優先する。

## 初回再現

- db4410e の build_signed_catalog にて、隔離用Registryの最初の本文権利から evidence を除いてテスト鍵で署名しても approved。署名者が欠落を発見できないと公開権限判定が成立する。Critical。実配信は隔離ガードの外。
- 同じキー集合 2、10、U+10000、U+FF21 で Python と JS の正準順が不一致。Medium。
- 次の操作は署名境界、DBと受験経路の検査・修正、C01〜C12の全件回帰と判定。
