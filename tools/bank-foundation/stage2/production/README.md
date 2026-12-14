# 第2段階・非公開の審査前処理（F05 / F06 / F09）

対象は既存 `contracts.bank_ir` の候補、非公開の原バイト列、該当版のルールと補足IR。試験サイトのモードや正式な承認・配信契約は変更しない。状態の上限は **pending_review（ローカル審査待ち）**、入稿判定は常に HOLD。正式な専門承認、公開権限の認定、R2登録、鍵・署名、過去問観測データの補完は行わない。

## 再現（tools/bank-foundation から、Python 3.12・POSIX・標準ライブラリ）

```sh
python -B -m unittest stage2.production.test_production contracts.test_bank_ir ledger.test_batch_ledger -v
python -B -m stage2.production.ir | python -B -m json.tool | cmp - stage2/production/production.schema.json
(cd stage2/production && sha256sum -c SHA256SUMS)
```

`verification.log` は新規9件と関連する既存14件。架空fixtureでの検証であり、実試験問題の検算・分類やライブラリの専門能力を確認したものではない。

## 経路と型

- `ir.py` の閉じた TypedDict が暫定正本。JSON Schema は形状のみ。サイズ・数値・キー重複・版・参照・来歴などは `receive()` の検査を必ず通す。変更時は必要に応じ型と版を更新し、上記コマンドで再生成。既存の原バイト列や配信形式を再構築せず保管する。
- `source` は既存の原典候補。原典・権利・正答根拠の各ダイジェストと実体、基準日を要求。法規は当該規則日と照合。原典系改変でも出所を必須にする。内容の合法性・正当性を形式検査だけで認定しない。
- `recipe` は既存決定論的レシピの成果の受領。上記2経路は候補構造検査の後、検証へ接続可能。レシピの自動実行はしない。
- `blueprint`（AI設計）、`direct_ai`（AI直接）、`knowledge_graph`（根拠あり命題）は同じ受領・証跡形式で、構造検査後も現状 UNSUPPORTED→hold。作問器未接続。知識命題のスパンはUTF-8原資料のバイト位置、終端を含まない。未登録経路や不正なIRはキュー投入前に拒否。
- 生成系譜、実素材の属性、観測区分 `observed`、審査状態を分離。Uは未知のまま。図・本文・選択肢は `Visible`、解説は私有原本から `Teaching` で構造検査し、両者を混ぜない。B小問依存は0起点で前の小問のみ参照可能。
- [v3の拡張演算・複素量・厳格受領方法](math-ir.md) は独立した選択肢。以下の省略形はv2互換用で、v3の受領には使えない。v2の制約の式は固定演算4種、既知の記号、桁数制限のある10進文字列を葉とした深さ8までの木。任意構文の解釈、式評価、単位整合、物理解の存在証明は行わない。その他の文字列や図はデータとしてのみ扱い、コード・HTML・ネットリスト等として実行しない。
- F09：ネット・素子・端子を別ID空間として保存し、多端子・並列素子を縮約しない。関係ノードは役割付き端子への接続と係数参照を保持。相互結合・制御・観測・相のfixtureを往復。技能・ファミリーは既存IR、求めるもの・解法は補足IRに残す。類似関係は相手ハッシュ・独立の証跡参照とともに保存。検索だけで重複判定を認めない。WL探索・属性付き同型判定・技能比較の自動化は未実装。

## 接続・再開

1. 信頼できる非共有ディレクトリに既存の `Ledger` と `private_store.PrivateStore` を作る。後者は0700、各物件0600、読み戻し、書換禁止。私有ファイルをGit/ZIPに載せない。1物件512 KiBまで。大きい原典は照合済み抜粋などを参照し、原資料との対応は別途確認する。
2. 根拠のバイト列を `store.put` してから `pipeline.receive(ledger, store, draft_json, descriptor_json, packet, rules_json, checks, environment)`。各JSONはbytes。environmentは実行環境・ロック版のSHA-256。返されたジョブIDと、後のリースのspecを非公開で保存。台帳の入力は原本・記述子・ルール・補足IRと候補IDを含むマニフェストのSHA-256。コード、検証器、環境の版が変われば別ジョブ。
3. `lease = ledger.claim()` がNoneなら終了。有限回のみ `receipt = pipeline.process(ledger, store, lease, checks, environment)`。検証器には正答・解説・制作側のヒントを除いた表示用JSONだけを渡す。solver、diagram、similarity、difficulty、logic、audit の6口。専門検証器は別途実装。ソルバーの独立選択結果を外側で照合。結果と証跡参照は `receipt` に返る。失敗を含め証跡ハッシュを私有ログに保存する。検査省略・未対応・例外・タイムアウト・不一致を合格にしない。
4. 再開は同じDBとCASを開き、既存リースの失効後に再取得。失効済み書込は Stale。審査待ち確認は `pipeline.cached(ledger, store, spec)`。入出力・参照証拠の欠損時は再利用禁止。壊れた物件は原本から同一ハッシュの内容を別の健全な私有領域に復旧。台帳の履歴は直接書き換えない。
5. 信頼するアダプターのみ同一プロセスで使用。宣言版・異なるハッシュは数学的独立性の証明ではない。画像・本文による暗示の排除、テキストの安全なレンダリング、無応答処理の強制隔離、専門承認・既存署名の照合は当層の保証外。停止しない関数を自動で中断する仕組みではない。既存承認経路へ代替接続しない。
