# C30 新B：完全オリジナル模試の隔離接続

正式表示は新B、保存・分析上の内部IDは旧Dのまま。開始要求には
`X-CBT-Mode-Version: 2` と `{"mode":"B","variant":"original-mock-v1","subject":"theory","request":"<UUID>"}`
を付ける。返された planId を既存 start → save → submit へ渡す。理論の選択Bは
開始後に表示された選択位置を submit までに選ぶ。ケースは
`cd online && node --test c30-original-mock.test.mjs`。すべて架空フィクスチャ。

## 専門工程の入力
1. 学習者の入力ではなく信頼された運用者が、catalog SHAに対し
   `ORIGINAL_MOCK_RELEASES` を独立管理する。例の構造：
   `{schema:"denken3-original-mock-owner-v1",catalog,releases:{theory:{manifest,admission,until}}}`。
   この候補はテストホストの安定本人履歴+LOCAL_STUDY限定。公開環境の登録手順ではない。
2. 既存のCAS形式のmanifest、admission、各row/metaを使う。manifestとadmissionのpurposeは
   `denken3-original-mock-owner-v1`、相互のピン、科目・ルール・版を照合。
   実測プロファイルは公式構成に照合して保持する。編成時には配置・配点・要求技能は変えず
   再利用区分だけ全Nへ制限する。観測された再利用率とは主張しない。
3. 候補は `category:"N", origin:"original"`。過去問祖先や原典由来の位置を偽装しない。
   別担当による審査の各proofに `use:"original-mock"`、original/rights/specialist/difficultyの
   証跡ピンと、内容・図・解説・配点のversionを付ける。admissionにも独立した
   `use:"original-mock", difficulty:"independently-calibrated", difficultyEvidence:<SHA>` が必要。
   ラベルやSHAは、校正・検算が実施済みであることの代替ではない。実運用に向けて
   独立した専門判定と校正資産を作るのはAstra担当。
4. 旧混合編成・未校正・演習用のみの証跡は流用しない。不足/不一致はHOLDで返り、
   代替問題や旧退役教材を開始しない。テスト用の架空ピンを実供給に使わない。
   本番反映、新教材制作・登録、配信権限拡張は行っていない。
