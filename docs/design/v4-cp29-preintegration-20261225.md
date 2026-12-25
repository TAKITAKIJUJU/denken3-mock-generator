# CP29 最終独立監査前準備（隔離候補・HOLD）
- 起点 CP28 本番コード e20cec72f20601cf8655ee62d9f8c5839ed59ca5、運用記録を含む親 e8f694ad416739ad8a36856c8fbc4e9f476e080e。
- CP25 b810d358bffba7f8332d705e0458120883c19e6d と CP27 b2a85bd7814a69eef6694879c0648c358db8d103 のコードのみ隔離統合。旧本番 presentation pin、active/resume、Track A、2モード維持。
- renderReview: 計算2WAYの既存誤答理由を正しい番号で表示。知識5肢・HOLD・answerOnlyの非漏出維持。CP25詳細を表示するには独立承認済みpinが必須。CP28の表・行タップ処理と詳細解説slot引数の両方を維持。
- 理論CP27はAの知識4〜5欄を許容する既存仕様に合わせる。旧全計算・B計算限定、2WAYと承認検証を維持。実候補の公開・承認は依然HOLD。
- CP25実389大問の候補indexは隔離実Workerで拒否。合成承認済みfixtureのみ詳細表示を試験。CP27候補9回やAG判定差・専門HOLD・既存初回履歴の衝突は独立証跡を参照。
- 本番Worker/R2/D1/23 bindings/共有枝は変更しない。正式STEP5B、Android実機、専門承認、Python環境HOLD5件は未完了。初回試験・再試験を区別し、未確認をPASSにしない。
