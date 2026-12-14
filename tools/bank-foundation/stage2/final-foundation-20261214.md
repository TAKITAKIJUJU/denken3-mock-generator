# 最終基礎工事 / 12月19日への引継ぎ

起点: e4b018b818c72e152e9380c44d167292870a092f（Sol限定監査）。
Antigravity 0e9fc4f9c29f250b922f8281054abe97689f1441 と Dots 1ec11b908f09930e2c28a0d89c108670bec64d5b は祖先。専用ブランチ `job/v4-foundation-final-dots` に小工程を fast-forward で保存。本番用教材とは分離。

- P1: Antigravity既存4件を Linux x86_64 / Python 3.12.16 で実行し4件PASS、skip 0。能力台帳やハーネスは再実装せず。根拠・版・再開と状態分類の合成確認で、専門的検出能力は未実証。既存の検出/見逃しの数字は変更していない。[`evidence/p1.txt`](evidence/p1.txt)
- P2: [単一fixture](bench/README.md#最終基礎工事単一fixtureの計測)で32編成×2、制約違反0。計時/RSSを除くJSON一致。既存ベンチ試験8件もPASS。候補不足・証拠不足・探索上限はHOLD、無効入力はERROR。未接続の方式はNOT_RUN。ローカルCPU/RSSでありWorkers実測なし。
- ロック再構築、過去の1,152編成、全件回帰・実機試験は再実施していない。作業範囲外の試験・認可は実施済みと扱わない。

## 19日に着手する順序

1. [共通契約とパイプライン](production/README.md): `source/recipe` を保全し、代表1系統の `blueprint/direct_ai/knowledge_graph` を、型付きIR・別立式・知識／法令のUNKNOWNで検証してから拡張。
2. [能力台帳・合成試験](quality/README.md): 専門的な見逃し・未実装を変えるには、図・式・解説・法令・独立性と変異ごとの負例が必要。自己seal・ハッシュ一致は真正性でも承認でもない。承認署名／権利とは別工程。
3. [難易度・編成](bench/README.md): 公開筆記観測とCBT未知を分離。アンカーは校正前。既存MRVを基準に同じ入力・seedで比較し、供給不足を構成緩和で隠さない。

この段階の基盤で未承認教材は正式受領・配信しない。受験時AI呼び出し、追加課金、公開範囲・D1の変更は行わない。

## P0の検証と残件

- P0-Aは信頼済み固定入口・Linuxの必要能力ありで限定PASS。二重forkの旧HOLDは独立観測者で再現し、停止と回収を分離。個別RLIMITの実行時readback、ACK前の実行拒否、タイムアウト・異常終了を検証。子孫全体の資源制限や任意コード実行はHOLD。詳細は[P0-A追補](P0-A-final.md)。
- P0-Bは[明示strictポリシー](production/strict.md)の審査前処理に限定してPASS。対象・ルール・日付・全検証役割・版・CAS再読込・リースを束縛。既定の互換経路は昇格不可。署名の真正性・審査者の資格・専門的妥当性は未判定。
- [統合ログ](evidence/p0-integration.txt): Python計47件 PASS、skip 0（ledger 9・production 9・既存証跡4・新規厳格12・隔離9・能力4）。スキーマ再生成一致、SHA256SUMS一致。
- [アンカー集計](evidence/anchor-summary.json): 公表筆記22回の1,056大問を候補として整理。難易度校正、実測正答率、本人評価、CBT母集団推定はいずれも未実施。私有候補資料はハンドオフ側に分離。
