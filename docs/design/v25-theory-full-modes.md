# v2.5 理論の模試2モード：隔離での検証

基準コミットは `9b9b7da70a0683f3e805a13afbec3156d5c6bec1`。
この工程の教材は候補であり、正式な承認・配信・難易度校正は行わない。
本番 Cloudflare、正式な学習履歴、公開範囲および main は変更しない。

## 2つの操作検証を区別する

| 対象 | 意味 | 本試験・正式供給との差 |
|---|---|---|
| オリジナル | 既存の模試画面で、A14＋B3を固定表示して90分、20解答欄、100点で通す。 | 公式の理論CBTはA14・B3「解答」で、Bには選択問題を含む。固定17問版に選択Bはない。本試験の難易度や得点分布を再現したとの主張ではない。 |
| 年度別改変 | 1対象回の原典を照合し、許可された少数枠だけを個別検証する。 | 残りにHOLDがあるなら対象回全体の受験は拒否。成功枠の隔離動作確認は別枠であり、不足分を別の問題で補わない。 |

公式出題形式：[電気技術者試験センター CBT方式のご案内](https://www.shiken.or.jp/shiken/cbt/)。
試験センターの公式資料は画面・レビュー報告に転載せず、元版と改変候補を区別する。

## 検算の境界

- 既存の3桁工学表示と、表示された五肢すべてに対する2%の近接ガードを再利用。
  2%は内部の品質基準であり、公式問題の基準ではない。
- 監査用データではなく、学習者に見える本文と五肢を別経路に投影して検算する。
  電磁気・静電気のモデルを回路解析器に通過したことにはしない。
- 過去問579大問と候補同士の文言比較は重複を減らす一要素。
  全過去問との回路同型・難易度の専門判定の代用ではない。
- 固定版で選択肢の表示順が数値昇順に変わる場合は、実際に表示する順で正答位置を評価し、
  安定した選択肢IDを維持する。
- Playwrightの360×780記録はChromiumの隔離環境での確認。端末・Android Braveの実測ではない。
- 合格判定を学習者へ保証しない。原典の史料的な配点と試作の満点を混同しない。

私有入力、実教材JSON、レンダリング画像、生成報告はGit管理の対象外。
正式な模試供給のゲートに隔離用の許可を転用してはいけない。

## ローカル再実行

依存は既存の v2.5 固定版。生成コマンドには非公開入力と新規出力先を用意する。

```sh
python -m denken3.engine_foundation.theory_full_exam \
  --bank /private/polished-bank.json --corpus /private/theory-579.jsonl \
  --private-output /private/original-exam.json --seed 20261218

python -m denken3.engine_foundation.theory_annual \
  --mapping /private/source-binding.json --mapping-sha '<別経路で検証したSHA-256>' \
  --corpus /private/theory-579.jsonl --frame /private/official-frame.json \
  --question-pdf /private/official-question.pdf --key-pdf /private/official-answer.pdf \
  --output /private/annual-partial.json --seed 20261218

PRIVATE_EXAM=/private/original-exam.json REPORT=/private/cbt-result.json \
  PRIVATE_SCREEN_DIR=/private/screens CHROMIUM=/path/to/chromium \
  PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs \
  node online/v25-theory-full-browser.mjs
```

ブラウザコマンドは年度別の部分試作JSONでも実行できる。部分版は正式年次枠と
区別するローカル用テストコースにしか供給しない。PlaywrightはMiniflare内の既存
HTML・Worker・採点・復習だけに接続する。正式な権限・難易度校正は付与しない。

既存Workerの履歴判定により、正式なオリジナル供給証跡を持たない固定コースは
一部画面で「旧D」と表示される。隔離テストではこれを偽装せず、新Bの通信上の
モード、受験・配点・復習だけを確かめる。現行の正式な新Bの提供経路と混同しない。
