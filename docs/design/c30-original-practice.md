# C30 完全オリジナル練習の供給口（隔離）
正式な新C（分野別演習）・新D（弱点補強演習）の保存上のIDは旧E/Fのまま。オンライン公開APIの新名称契約とは別に、既存のオフライン `registerStudy` / `prepareOverlay`（`online/personal-study.mjs`）の承認入力には従来の用途ID E/Fを渡す。新B（旧D）へ昇格しない。C30で正式教材の制作や承認は行っていない。

## 正式作問器が渡す契約
1. Draft: `schema: "original-practice-v1"`、`id, subject, day, skill, topic, revision, row`。原典番号や旧過去問先祖を付けない。 `producer: {route, implementationSha, assetsSha, familySha}`。routeは recipe / blueprint / direct_ai / knowledge_graph。SHAはゼロ以外の64桁小文字16進。familyShaは実質同族の判定を担当側で確定する。Source経路の改変教材は既存入力を使う。単独解答欄、理論・電力は5点、法規は6点で明示の日付・法令根拠を必要とする。同一科目の混在法令日はHOLD。
2. Approval: 既存 `personal_study_approved`、version=3、active、owner-isolated、`rights: "private-original"`、uncalibrated。用途 `uses: ["E"]` / `["F"]` / 両方、practiceApproved=true、reviewed日、attribution。packageShaはdraft全体、evidenceShaは別の独立証跡全体のcanonical fingerprint。
3. 独立証跡: 既存 `study-verification-v1` 形式。生成器と別のverifierSha、生成器と一致するproducerSha、producerの全項目を束縛するprovenanceSha（draft.producerのfingerprint）、visibleSha（科目・法令日・本文・図・小問、提示列・肢・点の投影。正答・解説は別検査）、assetRights（具体的説明）、用途、全肢判定と理由、解説検査。法規では既存練習の根拠書式からsourceDayを除く（原典なし）。targetDayと一次資料・条文・施行・適用範囲・経過措置・例外、および表示説明のbasisShaを持たせる。生成器の自己申告を独立検証として扱わない。候補とは別の信頼経路から初めてevidencePinを設定する。
4. `node --test online/c30-original-practice.test.mjs online/c29-law-practice.test.mjs` を先に通す。テストは合成契約であり実法令や教材品質の証拠にはならない。既存のローカル登録CLI `online/personal-rollout-pack.mjs` が独立監査ファイルと別途管理されたピン（STUDY_EVIDENCE_FILE/STUDY_EVIDENCE_PIN）を受ける。適格項目以外はHOLD。既存バンクは上書きしない。

原作は `origin: {kind:"original"}`・`originRef:null`。類似回避は同族で扱い、null同士を同一原典としない。旧改変版の表示・採点・grant・選択重みを変更しない。合成データの計算の正しさは実証していない。教材著作権、独立検算と全肢判定の実質的な品質はAstra担当。未校正のまま本試験相当と表示しない。
