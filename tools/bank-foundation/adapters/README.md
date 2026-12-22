# バッチ用オプション接続（本番Workerの依存には加えない）

本部品は教材候補の**機械検査で得られる補助証拠**のみを返す。独立署名・内容審査・配信可否を決めるAPI、教材登録、R2/D1への接続、外部AI呼出し、自動インストールは一切ない。探査データの不足を補完したり、模試の比率を変更したりしない。

## 実測と適用範囲

Linux x86-64、CPython 3.12.16で試験。既存の固定26パッケージ環境では下記6候補はすべて未導入。既存環境を壊さず、公式PyPIの各対象ホイールをSHA-256確認した上で、独立環境でオフライン再構築。正確な版、個別ハッシュ、証拠は `optional-cp312-linux.lock` と `isolated-four.json`。別OS・ABIは未試験。依存物バイナリは配布しない。

|候補|用途と実装|採用判断|
|---|---|---|
|NumPy 2.3.5|小規模な実行列の求解、残差、悪条件/特異/非有限値の拒否|独立環境で測定。浮動小数による補助証拠とし、正答証明に単独使用しない。|
|SciPy 1.17.0|CSC疎行列から別APIで求解。同じ行列なら立式上の誤りは共有する|NumPyと同様。2つが一致しても教材の独立検算完了ではない。|
|NetworkX 3.4.2|小型受動回路の端子・接地・受動素子種類・多重辺の種類と多重度を保った同型照合|名前替えの陽性・異素子多重度の陰性を試験。値だけ違う問題は近縁候補。能動素子・極性・多端子回路は対象外。|
|RapidFuzz 3.14.3|原文をNFCに留めて文字列類似度を得る|人による照合順の候補。高スコアは同一性を、低スコアは新規性を証明しない。単位や添字を過剰正規化しない。|
|OR-Tools 9.14.6206 候補|整数による全異制約・上限付き割当の接続例|固定環境未導入・未実行。現行の小型バンク選択に置換しない。追加導入前に全依存ロックと、現行方式との同一制約での比較が必要。時間切れを「解なし」と報告しない。|
|Lcapy 1.26 候補|整数値の受動抵抗直列だけを許す試験アダプター|固定環境未導入・未実行。SymPyを内部使用するので同じ仮定に対する検算を独立と二重計上しない。変形・スイッチ・端子極性を含む本格検証は後工程。|

固定版の欠落・不一致は `Hold`、プローブには `HOLD/...`。異常をPASSに変換しない。`probe.py`は結果がHOLDでも環境棚卸しとして正常終了するため、CIによる正式承認判定には使用しない。`rebuild.py`は指定したロックの対象がすべて機械検査済みでなければ失敗する。

## 再開・再構築

このディレクトリから実行。wheel取得だけネットワークが必要。実CBTの運用中はこのコマンドを呼ばない。
```sh
python fetch_optional.py .test/wheels numpy scipy networkx rapidfuzz
python rebuild.py .test/wheels optional-cp312-linux.lock .test/new-venv isolated-four.json
```
初回の取得には既存の `packaging` が必要。再構築ではシステムPythonの `venv`/`ensurepip` のみを使用。`pip install --no-index --require-hashes`、`pip check`、合成フィクスチャの順で検査する。ネットが一時不安定なら正規取得できたwheelを再利用する。承認済みのロックに一致しないwheelを代替しない。数値ライブラリだけを使う場合は `numerics-cp312-linux.lock` を選べる。パッケージの起動・ネイティブライブラリ等を含むため、将来の計測は同じ基盤で行う。`msInclFirstImport` は初回の試験全体の時間であり、模試全体の生成速度ではない。

### ライセンスと一次資料
- [NumPy solve](https://numpy.org/doc/stable/reference/generated/numpy.linalg.solve.html)、[NumPy license](https://numpy.org/doc/stable/license.html) / [SciPy spsolve](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.spsolve.html)、[SciPy license](https://github.com/scipy/scipy/blob/main/LICENSE.txt)。上流はBSD系。wheelは同梱BLAS等の追加通知を伴いうる。実物のLICENSEのSHAを記録。
- [NetworkX isomorphism](https://networkx.org/documentation/stable/reference/algorithms/isomorphism.html)、[license](https://networkx.org/documentation/stable/license.html) はBSD-3-Clause。[RapidFuzz ratio](https://rapidfuzz.github.io/RapidFuzz/Usage/fuzz.html)、[license](https://github.com/rapidfuzz/RapidFuzz/blob/main/LICENSE) はMIT。個別の実ファイルも検証ログに記録。
- [Lcapy overview](https://lcapy.readthedocs.io/en/latest/overview.html)、[licence](https://github.com/mph-/lcapy/blob/master/LICENCE)。LGPL系。採用時は固定する配布物・再配布形態と依存物の条件を確認。[OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver)、[license](https://github.com/google/or-tools/blob/stable/LICENSE) はApache-2.0。これら2点について再配布許諾を一律判定していない。

### 実装・検証の引き継ぎ

通常の実装と検証はDotが担当する。[現行運用ルール](../../../AGENTS.md)
日常の受験経路は変更不要。上記4件は既存の審査工程の**補助**として必要箇所だけを呼ぶ。未採用2件は、現行方式より効果が見込める回路・割当フィクスチャを先に用意する。候補版だけで自動承認せず、各依存をwheel単位で固定し、原典情報・別経路の立式・実教材・法令基準日・権限を従来手順で検証する。
