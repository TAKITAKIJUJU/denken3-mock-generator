# v2.6 増刷・計算演習追加手順（Dot）

対象は dcd9d1c9fb3d4a9f302e7902a97e781d782d4ca5 以降の本人専用構成。基準 Worker は a707152c。実施時に現行版、21バインディング、カタログと各承認期限、切り戻し先を照合する。以下の準備コマンドはすべてリポジトリ直下でローカル実行する。Git 外の本人専用領域の絶対パスを使い、本文・選択肢・解説・シークレットをログに残さない。出力先は未作成とする。CLI はアップロードしない。

## 演習5セットを保持して4セット追加

既存 [本人用演習手順](owner-calculation.md) の OWNER、CURRENT、PREVIOUS、NEW を使う。BASE は前回承認した5セットのディレクトリ、BASE_PIN は保管済み practice.json の SHA-256。いずれも本番版との一致を確認する。

```sh
set -eu
umask 077
export PYTHON="$(command -v python)"
node online/calculation-owner-build.mjs verify "$BASE" "$BASE_PIN"
python -m tools.calculation_extension "$EXTRA"
```

EXTRA は新規4セットだけの JSON 配列。電力は送電（電圧降下・損失・効率など）と変電（巻数比・電圧変動率・短絡・並列運転など）。法規は需要管理（需要率・不等率・利用時間など）と設備効率・力率改善（全日効率・コンデンサ容量など）。各5問、電力25点・法規30点、各15分。法令知識の追加はない。旧版の電力・法規と同一の問題や着眼点がないか、式、誤答理由、単位、類似度を本人用の原本と照合する。コードは固定レシピとの一致、正規化後の同一本文、ID重複などを検査する。意味上の類似性は別途審査する。

本人限定の承認後、GRANT に scope（owner-personal-only）、catalog（OWNER のハッシュ）、sourceSha256（EXTRA のハッシュ）、baseSha256（BASE_PIN）、until（BASE の期限と同じ Unix 秒）を設定する。ハッシュは全て生バイトの SHA-256 小文字。承認票は電子署名の代用にはならない。

```sh
node online/calculation-owner-build.mjs append "$OWNER" "$EXTRA" "$GRANT" "$OUT" "$BASE" "$BASE_PIN"
# PASS 9 の後ろの値を別途照合し PIN に固定
node online/calculation-owner-build.mjs verify "$OUT" "$PIN"
python -m tools.production_cbt --manifest "$CURRENT" --resume-manifest "$PREVIOUS" \
  --practice-pack "$OUT" --practice-sha256 "$PIN" --output "$NEW"
```

旧過去問4回とアーカイブ101回で計1,428大問。過去問旧版の再開設定は現行と揃える。既存のセット順・キー・期限を維持するため、5セットと追加分を連結して build し直さない。追加対象は **OUT/practice.json の sets の末尾4件** の key に対応する cbt/calculation-owner/v1/ 以下の4ファイル。practice.json はローカルの Worker 生成専用である。演習だけを反映する場合は、両自然再現模試のバインディング値を維持し、次節を飛ばす。

## 理論第1回を固定して第2・3回を準備

BATCH は承認済みの3科目各1回の v2.6 元 JSON。FIGURES は理論の 20260322 と 20260830 の日付文字列をキーとし、各18大問の原典で図の有無を照合した真偽値配列を持つ JSON。2025年度を調整、2026年度を評価に使う。未確認の欄を false で埋めない。SEED は整数。

```sh
python -m tools.v26_extend_theory "$BATCH" "$FIGURES" "$SEED" "$CANDIDATES" \
  "$OLD_MOCK/OWNER_NATURAL_V26_RELEASES.json" "$PREVIOUS_SHA256"
```

PREVIOUS_SHA256 は承認時に別途保管した旧設定ファイルの生バイトの SHA-256。CLI はこの値を照合してから、旧設定の zipSha256 と BATCH の生バイトの SHA-256 を比較する。zipSha256 の対象は変換前の JSON であり、ZIP 化や JSON 再整形で値が変わる。各科目の manifest、admission にも同じ値があり、旧承認票の sourceSha256 と一致すること。これらの値と各オブジェクト自体のハッシュを取り違えない。CLI の検査は初回の入力照合に限定し、承認期限と各大問の再照合は従来どおり retainFirst が担当する。

候補の状態は audit_pending。holdout_2026 の差分を確認し、過去問類似度、全選択経路の配点・正答位置、図、原典、2WAYを別途監査する。ホールドアウト結果で再調整しない。HOLD の場合は公開を止め、候補不足や入力の不一致を点検する。電力は知識カードの拡充・監査後に別途増刷する。

OLD_MOCK は現行3科目各1回の承認済みパック。承認済み MOCK_GRANT には scope（owner-personal-only）、sourceSha256（CANDIDATES のハッシュ）、previousSha256（OLD_MOCK/OWNER_NATURAL_V26_RELEASES.json のハッシュ）、replacesRoute1（既存の theory と power）を指定する。UNTIL は新承認期限の Unix 秒。

```sh
node online/v26-personal-build.mjs "$OWNER" "$CANDIDATES" "$MOCK_GRANT" "$UNTIL" "$MOCK" "$OLD_MOCK"
```

第1回の全大問ハッシュと旧承認を照合してから再開用の旧ピンを新設定に含める。旧ピンは第1回限定で旧承認期限も守る。現行設定が異なるときは切り替えない。追加対象は MOCK/cbt/v26-owner/v1/ のうち未配置のキーだけ。第2・3回の新規大問と各科目の新しい目録・承認を含む。既存の第1回大問は同一キーを再利用する。OWNER_NATURAL_V26_RELEASES.json は既存バインディングの設定用。

## 本番反映の依頼を受けた場合

1. 既存の非公開 BANK だけに、承認済みの不足ファイルを同名の相対キーで追加する。同名異内容なら停止。既存キーの上書き・削除、DB移行、GUEST_BANK への追加は不要。
2. 新旧全対象を空の READBACK へ同じ階層で読み戻す。演習はローカルの索引と合わせて検証する。模試も反映する場合は次の後半も実行する。

```sh
cp "$OUT/practice.json" "$READBACK/practice.json"
node online/calculation-owner-build.mjs verify "$READBACK" "$PIN"
python - "$MOCK" "$READBACK" <<'PY'
from pathlib import Path
from hashlib import sha256
import sys
local, back = [Path(p)/"cbt/v26-owner/v1" for p in sys.argv[1:]]
keys = list(local.iterdir())
if not keys or any(sha256(p.read_bytes()).hexdigest() != p.name or
                   sha256((back/p.name).read_bytes()).hexdigest() != p.name for p in keys):
    raise SystemExit("HOLD")
print("PASS", len(keys))
PY
```

3. NEW のモジュールを既存の unifiedHandler 経路で反映する。21バインディングを保持し、模試増刷を同時反映するときだけ OWNER_NATURAL_V26_RELEASES を検証済みの新設定に更新する。OWNER_NATURAL_MOCK_RELEASES と CATALOG は維持する。
4. 未認証の過去履歴401、ゲスト0、本人の過去問105回、旧ルート1再開、v2.6第1回の履歴復元、新旧演習各3セットと採点・復習を確認する。異常時は Worker とバインディングを控えた版へ戻し、D1・R2 は保持する。旧版では追加分は利用できない。

## 作業台帳

基準 dcd9d1c9fb3d4a9f302e7902a97e781d782d4ca5。git pull --ff-only と AGENTS.md 再確認済み。本番、Drive、既存データは未操作。次の作業は上記の本人用入力での生成と監査。非公開第1回の実データを使った成立性と実配信は未確認。

- denken3/engine_foundation/v26/{assembly,comparisons,diagrams,explanations,route,scalars}.py、tools/{v26_extend_theory,calculation_extension}.py を変更。組合せ系列と一括編成、基礎8系列、固定計算演習、オフライン生成を追加。
- online/{calculation-owner-build,contracts,owner-natural,v26-personal-build}.mjs を変更。演習追補と初回ハッシュ固定、履歴再開に対応。
- tests/{test_v26_series,test_calculation_owner}.py、online/{calculation-coexistence,calculation-owner-fixture,calculation-owner.test,owner-natural-v26-browser,owner-natural-v26.test}.mjs、本文書で試験・運用を整備。
- python -m pytest -q tests/test_v26_series.py tests/test_calculation_owner.py は7件成功。理論は54大問の系列重複なしと第1回固定の追加編成を別々に確認。図の有無はテスト用ラベル。新規SVGは4系列×7種類でChromium実測の文字重なり・枠外0件。
- CALCULATION_COEXISTENCE=yes CLOUDFLARE_CF_FETCH_ENABLED=false node online/owner-natural-v26-browser.mjs は360×780で成功。PLAYWRIGHT_MODULE と CHROMIUM はローカル絶対パスを設定。ローカル21バインディング、合成過去問旧4＋新101、旧ルート1再開、合成模試3科目、既存相当の合成5セットと実生成4セットを使用。演習45問の切替、採点後の模試・演習12履歴の再読込を確認。

### 全体回帰検証

実装 b61a338d8b52cb3a699be0da2071998dcfa3407a。各コマンドの終了を待ち、以下の順で単独実行した。いずれも終了コード0。

1. python -m pytest -q -rs tests tools --ignore=tools/ocr は2,983件成功、失敗0、サブテスト33件成功、非公開電力素材・カタログ依存12件スキップ、警告3件、1,113.59秒。ローカル依存パスに boto3 等を追加して実行。
2. OCR専用環境の python -m unittest discover -s tools/ocr は4件成功、失敗0。
3. online で npm test は207件中199件成功、失敗0、中断0、非公開入力依存8件スキップ、446.08秒。

本番の実データ依存試験は上記成功数に含めていない。オンライン反映は行っていない。
