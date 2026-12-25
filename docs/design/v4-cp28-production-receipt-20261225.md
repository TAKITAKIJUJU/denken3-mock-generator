# CP28表示修復単独 先行本番反映（オーナー限定例外）
- 固定コード e20cec72f20601cf8655ee62d9f8c5839ed59ca5、オーナー承認例外文書コミット 01a57968f82d8b1a31c65ad1de2b0c990ddc8cc6。CP28のみ、恒久的品質ゲート緩和なし。
- 正式STEP5Bと本人Android実機は反映後に延期、いずれもHOLD。Python残5件は同じ環境のCP23基準で5件とも同じ安全ゲート拒否再現（読み取り専用 /tmp/.git）。いずれもPASSにしていない。
- 固定候補のCP26単独資料は https://drive.google.com/file/d/1P3J294FQ_3oVDIOsS-Eil5jfg_yXS1LP/view （SHA256 c405286d1e95080192b526684a094fff359005ecd88ff01d61950e18d459e89f）。
- 事前バックアップ: https://drive.google.com/file/d/1_L-0CAKILe__q-P3T0uolVUmHW3Ijsvt/view SHA256 da96819bc7bb6b00a6913d77ed33dec3e8ef5163d622987b935713e5dbe8d285、非公開・実バイト読戻し一致。3 DB隔離復元 integrity/FK PASS。
- 本番R2に71新CASのみ追記。72件ではない：最初の1件はapplication/json応答をAPIがパースしたので再取得し正規SHA、実R2のETag/sizeを照合して保全（再書込みなし）、残70件は実読戻しSHA-256一致。既存1438→1509、旧オブジェクト変更・削除0。公開R2 219→219、変更0。
- 本番Worker version c701e557-3b69-4134-939b-0c781204f2d8（42）、deployment 85f1c4c7-2981-4038-abbf-f1f03fb5fbfe、100%。切戻しは直前 b26862a6-1290-47bb-86b8-501a290c566b（41）。旧CP22 d08f41fe-09fd-4043-abd7-94545f05da25 も保全。
- presentation pin 57cd2c52faaba9da8a08775003defc08de7479df70b221a51824a7f37109c911。実本番の25モジュールが隔離候補と完全一致。CP23比3モジュールのみ変更、22同一。23 bindings・runtime完全一致。CP25追加解説もCP27模試・エンジン変更も混入0。共有枝、CP25/26/27は未変更。
- 本番安全スモーク10 GET PASS：トップ表示CP28修復CSS、旧ルートredirect、未認証owner経路拒否、ゲストに私有教材なし。実ユーザー受験・履歴操作なし。正式Android実機・独立監査未実施。
- 事後D1 3 SQL export全実バイト・SHA・schema/rows一致、隔離復元 integrity/FK PASS。R2反映後再一覧完全一致。採点・履歴・認証・D1保全。切戻し不要。
- Android本人は https://cbt.tshr-admin.com/ をBraveで更新し、表、分数、図拡大、2WAYと既存履歴を確認。正式STEP5Bは別途Codexが独立判定予定。CP25/27は公開未承認。

- 事後バックアップ: 非公開Drive https://drive.google.com/file/d/18V67wptrle8rpbv_WbS4QhIufVFC-s0b/view、SHA-256 `fcfb8648bb9e216adf1c11124e851321117ff6441e00c5b23be788d5f1cd2d09`、実バイト読戻し一致。
