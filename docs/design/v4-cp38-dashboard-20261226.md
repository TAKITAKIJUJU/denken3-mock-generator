# CP38 過去問専用成績ダッシュボード（実装チェックポイント）

基準：CP37オフライン廃止固定コード 8ab2fb2e93b90fd02d36adfd819465a8c35858d3 / 台帳 e7669884ea6f9b20dba1842b37f85a0ffa0e831b / 本番 Worker 1c94cf5f-8ca7-4272-ad7d-a2ce88cfe96d。Antigravity教材品質候補 cp37/quality-improvement-20261226 は別枝、作業開始時点未反映。CP37オフライン廃止、CP34/35/36、正式STEP5B保留を保持。

- モード先・科目後、本人オンライン過去問のみコンパクト平均/前5回比・スパークライン・最低・60点到達・優先復習。ホームカードは折りたたみ、結果・解説・開始は既存APIのまま。独立点数履歴ボタンはホームから外し詳細とカードへ。
- 既存D1の採点済みスナップショットから、所有者限定・読み取り専用の既存 past-history API を拡張（dashboard=1）。正確な版識別、フル100点と抜粋・異なる満点を分離、未選択Bと未提出・模試を除外、ID重複排除。点数計算エンジン・DBスキーマ不変更。
- 厳格な現行101アーカイブSHAの原典 section/part/正答/配点対応表。分野は実snapshotタグ優先、CP25の根拠一致かつ曖昧でない照合、CP34限定採用済みの確実な対応を利用。根拠なし未分類。未取得項目は空欄。旧版は正確な版が得られる場合のみ、取得上限あり。A/B配点は実スナップショットと得点・満点総和が一致時のみ表示。
- CSV UTF-8 BOM/CRLF、全セル引用・ダブルクォートエスケープ、数式注入対策、本文/選択肢全文/認証情報なし。受験単位と設問単位、選択科目または全3科目。初回記録・再受験は同科目・年度/試験期の記録順。7日経過は参考のみ。
- Moto g53j 5Gメイン、AQUOS R6も継続。CSS幅360/393/412、白背景、軽量SVG、詳細遅延描画。実機未確認。
- 変更ソース・bundle作成済、Node関連26 PASS/1既存SKIP。Chromium・実データ照合・最終界面・本番前バックアップ/反映・証拠は次の検証工程。中間コミットは未反映。

## CP37競合解消・最終検証
CP38初回実装固定 d983daa86f6e28ed352d59ff17e02ba8ba1518fd。検証中にAntigravity CP37 e8347ae99f052073770b92fd74dd87f889849a88 が Worker 2868b881-a9ac-40a9-bbfb-f12dbd52cdfd / deployment 6d6e4af4-760b-406b-ab28-bdfc95a7d754 に100%反映されたことを検出したため、アップロード前に直列化。実稼働28 modulesとGit照合、新presentation pin eaf220a038cb5517ebba4832f27768aed9821bd4e983410ede68669d7b551242、108 paper identities不変・新44 object全SHA一致、105 active/128 resume・CP34 pin・practice/TrackA release envelope完全同一。AGの小型SVG・表・通常文字純黒CSSとJSを採用。CP37オフライン廃止（manifest/pack 410、SW退役）を維持し、AG versioned contentSha / CP36 base contentSha の両方を既存未同期結果救済で受理。AG新規オフライン機能復活は不採用。
事前D1 3件のSQL exportはAG反映前後同一、整合性・FK・暗号化済みDrive読戻し確認。最新バックアップ 1ekWTcpRZM_XHWZVue0Se6fRt9vcp06bv / SHA256 7af79dc7962a1caafdee07aa7820ebf0f9e21d580b8405302a56b10e44e9f683。切戻し AG CP37 2868b881-a9ac-40a9-bbfb-f12dbd52cdfd（オフラインUI再出現するため不具合時のみ）、旧履歴・未同期保全。
実保存結果照合：共有枠 理論6採点済（直近5平均67、最低55、60点以上4）、別枠 理論1採点済。共有枠の120採点欄は既存スナップショット・CP36実reviewの正答番号に完全一致。分野56/120欄（残り未分類）。電力・法規は採点済みなし。実データを変更せず、試験記録の生成は隔離Miniflareのみ。Chromium 360/393/412で3科目×コンパクト/詳細、年度折畳、CSV4種実ダウンロード、CP34/CP35復習、履歴同期と退役確認。実Androidは未確認。


## CP38 最新本番（2026-12-26 JST）
- Worker 5683f4a1-52cd-427d-9dbd-07beb3be6f0b 100%、deployment d9b14f4b-6f89-4025-8836-d0aab3581940、実コード eee8abb5626c8e624c4dd9d5dd11a5b791d1f171、切戻し AG CP37 2868b881-a9ac-40a9-bbfb-f12dbd52cdfd。
- AG CP37新presentation pin eaf220a038cb5517ebba4832f27768aed9821bd4e983410ede68669d7b551242・44/44 shard SHA、23 bindings・250ms runtime・28 module実一致。D1 3DB 事前事後完全一致、R2書込み0。CP34/35/36保全、オフライン受験/取得は廃止（旧未同期のみ救済）。
- 過去問専用成績分析・折畳ホーム・受験/設問CSV、Node31 PASS/1SKIP、Python25 PASS、Chromium 360/393/412 ダッシュボード15/15・同期6/6・退役4/4、本番未認証19スモーク合格。実Android・正式STEP5B・独立承認・Python既知環境HOLD5・旧履歴統合は未完了。
- 非公開最終ZIP https://drive.google.com/file/d/1_CbbYEtYzRyDQ1-lWm3ddnEHfhe1GBlx/view SHA-256 23bf17048b3ab2f3a764646f4991d73e8a311809b33fdcf59367b24f6c353bcd 読戻し完全一致。事前/事後暗号化バックアップ・実画面・検証・CSV定義・復旧手順同梱。
- 次作業はCP38専用枝最新HEAD起点。AG CP37・オンライン専用・既存画面と成績集計を消失させない。未承認候補の混入禁止。
