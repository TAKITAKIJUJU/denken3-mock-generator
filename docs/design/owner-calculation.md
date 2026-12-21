# 本人専用の計算演習を追加する手順（Dot 用）

対象は本番の unifiedHandler。標準ビルドに検証済みの演習索引を埋め込む。追加の環境変数、D1 移行、カタログ再発行は不要。隔離用の --integrated-owner や OWNER_V25_SUPPLY は使わない。過去問公開表・旧版再開表・自然再現模試の設定は現行版を維持する。

## 非公開のローカル作業

リポジトリ直下で依存関係を準備し、Node と Python の実行環境を揃える。以下のパス変数はすべて Git 外の本人専用領域に設定する。シェルトレース、本文・応答のログ、公開 CI は使わない。

- OWNER は現行 CATALOG とバイト単位の SHA-256 が一致する本人用カタログ。再整形しない。
- SOURCE は承認対象の既存 learner JSON を並べた UTF-8 の配列。理論は compilation.status が PASS の theory bank（電子回路・単相交流）または v25-theory-practice-expansion/1 とその bundle。電力（配電等）と法規（施設管理、2026-04-01）は v25-sector-set/1 の practice。各セットはゲート通過済みの計算 A 5問。知識混在、B、未検証、重複 ID、2WAY に変換できないものは保留。3科目を必ず含める。同一分野の表示順は入力順。1セット15分、理論・電力25点、法規30点。
- 既存の隔離用資料だけでは公開許諾にならない。問題・解説・図・正答位置・法令基準日を確認し、本人利用限定で承認した組だけを使う。GRANT は scope が owner-personal-only、catalog と sourceSha256 がそれぞれ OWNER と SOURCE の生バイトの SHA-256（小文字）、until が承認期限の Unix 秒である JSON。これは運用上の照合票で署名ではない。期限後は演習の復習も停止する。
- CURRENT と PREVIOUS は現在の過去問マニフェストと再開専用の旧マニフェスト。現行版で旧表がない場合だけ --resume-manifest 引数を省く。OUT は未作成ディレクトリ、NEW は未作成の .json ファイル。

```sh
set -eu
umask 077
export PYTHON="$(command -v python)"
node online/calculation-owner-build.mjs build "$OWNER" "$SOURCE" "$GRANT" "$OUT"
# PASS の末尾の SHA-256 を照合し、承認した値を PIN に固定
node online/calculation-owner-build.mjs verify "$OUT" "$PIN"
python -m tools.production_cbt --manifest "$CURRENT" --resume-manifest "$PREVIOUS" \
  --practice-pack "$OUT" --practice-sha256 "$PIN" --output "$NEW"
CALCULATION_COEXISTENCE=yes CLOUDFLARE_CF_FETCH_ENABLED=false \
  node online/owner-natural-v26-browser.mjs
```

ブラウザ試験は PLAYWRIGHT_MODULE（Playwright の index.mjs の絶対パス）と CHROMIUM（実行ファイル）を指定する。合成データだけで動作する。verify はキーごとの SHA-256、索引とカタログの対応、5肢・配点・図・2WAY 表示契約を検査する。設問の内容監査は別途必要。

## 本番反映時のみ

1. 現行 Worker と21バインディングの控えを照合する。基準は 23655ed8-697c-4ed9-9f0e-07c580795622。差異があれば新しい現行版と照合し直す。
2. 非公開 BANK に OUT 配下の **cbt/calculation-owner/v1/＜64桁の SHA-256＞** だけを同一相対キーで追加する。1セット1ファイル。既存キーは同一内容なら再利用し、上書きしない。practice.json、入力、承認票、Worker モジュールは R2 へ置かない。GUEST_BANK、cbt/v1、旧ルート1、v2.6 のキーは変更しない。
3. 空の READBACK に上記キーを同じ階層で読み戻す。ローカルの索引と組み合わせて次を実行する。欠損・不一致時は反映を止める。

```sh
cp "$OUT/practice.json" "$READBACK/practice.json"
node online/calculation-owner-build.mjs verify "$READBACK" "$PIN"
```

4. NEW のモジュール一式を既存手順で反映し、21バインディングを全継承する。特に CATALOG、OWNER_NATURAL_MOCK_RELEASES、OWNER_NATURAL_V26_RELEASES、DB、PASSKEY_DB、ゲスト設定を保持する。未認証の過去履歴401、ゲスト0、本人過去問105回・1,428大問、自然再現模試各1回、既存履歴からの旧ルート1再開、分野別一覧・開始・採点・復習を確認する。
5. 異常時は直前の Worker へ戻す。D1、R2 は巻き戻さない。旧 Worker では新演習を開けない。次の更新でも開始済み演習を維持するには同じキーと並びを保持し、承認期限内に更新する。SOURCE が変わると全キーが変わるため、差し替え時は先に旧版再開の設計を行う。

## 作業台帳

基準は v2.5/engine-foundation の 7b90314c36fcba3851fdca97253ef45c80c8c5c1。git pull --ff-only 後に AGENTS.md を再確認した。変更範囲は次のとおり。

- online/{owner-natural,contracts,plans,worker}.mjs と templates/{production,personal-practice}.js で本人向け固定演習の一覧、選択、再開、採点、復習を追加。
- tools/{production_cbt,calculation_sets}.py と online/calculation-owner-build.mjs でパック構築・検証とビルドを追加。
- tests/test_calculation_owner.py、online/{calculation-owner.test,calculation-owner-fixture,calculation-coexistence,owner-natural-v26-browser}.mjs と本文書で検証と反映手順を整備。

ローカル実測記録

- python -m pytest -q tests/test_calculation_owner.py tests/test_production_cbt.py は10件成功。合成比較コーパスで実生成した5セットと改ざん拒否を含む。
- node --test online/calculation-owner.test.mjs は1件成功。
- 上記 Chromium テストは360×780で成功。21バインディングのローカル構成、未認証の過去履歴401、ゲスト0件と演習拒否、過去問105回・1,428大問の一覧と1回の開始、旧ルート1の開始済み受験再開、新規開始停止、v2.6 各1回の開始、計算演習各1セットの採点、全15問の2WAY切替と履歴再読込を確認。演習を外した従来の合成構成（理論3・電力3・法規1）でも同じブラウザ試験が成功した。
- 本番操作なし。実データと現行設定の照合、本人向け承認、R2追加、Worker反映は未実施。再開時は冒頭のオフライン検証から行う。
