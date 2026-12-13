# 工程3 独立監査引き継ぎ（ネタバレなし）

対象は job/v4-phase3-dots の最終HEAD。起点は監査済み d49dade210d4295115e0e9cc9a5ef49d6b090130。作問者・統合担当によるテストは独立専門承認ではない。結果を公開・本番・工程4へ転用しない。別枠Codex/Workの開始は所有者の指示を待ち、この文書を読んだだけで起動しない。

## 再現
ロック済み Python 3.12 / SQLite FTS5 trigram、Node / Workerd、Playwright + 有効なローカル Chromium を準備。通常のテスト選択・マークを外さない。

```sh
npm test --prefix online
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a
.venv/bin/python -m denken3.phase2_review
.venv/bin/python -m denken3.phase3 summary theory-c
.venv/bin/python -m denken3.phase3 summary theory-d
.venv/bin/python -m denken3.phase3 summary power
.venv/bin/python -m denken3.phase3 summary law
```

同じソース・環境で `prepare <scope> --request <new-id>`、次いで `inspect <scope> --request <same-id>`。私有出力の `blind/` だけで独立に解き、回答と判断を凍結してから `expert/` の比較に進む。両方を最初に見て合格としない。図と選択肢の表示、最終値と丸めの階段、物理的な成立式、条件の変形差、不要手掛かりを現行生成データで確認。ローカル `manifest.json` はソース版と全ファイルの束を固定するが改ざん耐性のある外部署名ではない。別のチェックアウトで恒久署名の代わりにしない。

理論Dで許可済みの読取専用原典DBがある場合のみ `prepare theory-d --request <new-id> --catalog <private-readonly-db> --catalog-sha <sha256>`。再読込には `inspect ... --catalog-sha <sha256>`。元アーカイブ、公式PDF、正答、原典・検算出力・私有履歴をGitやチャットへ置かない。元DBへの書き込み・認証変更を行わない。外部送付は別許可が必要。

## 独立の判定軸
1. **C**：合成2回の18/18を実回0と区別。出所/版/枠、B小問依存と両経路、候補ID/family、点数の変更・抜き・順序変更・別枠入替・無変更・禁則指定を破損入力で再現。理論の二つの実代表回は同一の形式でも選択肢／図／出題時点が異なる。紙面と元DBの正規化を全項照合するまでは承認しない。
2. **D**：新構造2系統と固定R4（事前生成、18大問・22欄）を別集計。検証者が独立に表示値から計算し、全肢と近似範囲を検証。固定の選択B両経路、位置連続、前版との新規性。同型・強類似・未知に適切に留保。原典の字面照合や13ペアの結果は新規性の実地保証ではない。
3. **電力・法規**：電力4/9分野と法規の計算/知識の代表断片を全回と区別。法令の架空スナップショット、適用日欠落、期間、例外、不明、矛盾、タイムアウト扱い、資源上限、版失効。現実の省令・解釈・取扱の適用可否は別監査。実日付や法令IDだけでは承認しない。技術基準の改正後本文を古い試験へ流用しない。
4. **説明・図・難度**：式が使える条件と理由、単位と途中式、誤答肢の根拠、回路端子と符号、図と本文の同値性。Android実機とChromium幅相当を分け、文字拡大・ズーム・グラフラベルを別確認。問題を増やしたことや時間推定だけで学習効果／本試験難度と判定しない。初見で未受験の教材は解答開示なしに本人が受験した後、時間と誤答理由の分類を用いて校正。実測未実施。
5. **失効・保存**：本文、図、解説、採点、原版、レシピ、知識、検算器、規則、選択肢、依存を各々変更して古い証拠が拒否されるか確認。ローカル束だけに新しい認証を付与しない。既存Schema2の鍵/権利/専門契約、未開始計画、E上限、48ジョブ、exact replay、既に開始した版と履歴を保持。本番Schema 2拒否を旧テストで再現。
6. **ステータス**：P3-01〜14の隔離実装、実原典との一致、原典改変/再配布の権利、独立専門承認、Android実機、公開を独立に記録。追加有料API、第三者への自動送付、デプロイ、mainマージ、工程4は禁止。

資料入口：[工程3進捗台帳](v4-phase3-progress.md)、[正式要件](v4-requirements.md)、[前工程独立監査](v4-phase2-independent-audit.md)。実筆記原典の公表元：[電気技術者試験センター 過去問題・利用上の留意点](https://www.shiken.or.jp/chief/third/qa/index.html)。
