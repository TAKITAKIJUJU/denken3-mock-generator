# 非公開R2の原典チェックポイント

対象は理論・電力・法規の原典カタログ。新しいCodex環境では、保存済みの
チェックポイントIDを指定して、教材アーカイブを添付せずに作業を再開できる。
利用権限を確認済みの私有データを扱い、展開先はGit管理外の `.catalog-data/` に置く。

## 新しいCodex環境で復元する

`job/source-catalog` をチェックアウトし、Codex環境設定に
`AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY`、`R2_ENDPOINT_URL`、`R2_BUCKET`
を設定する。バケットは `denken3-private`。R2のS3互換エンドポイントを送信許可リストに
登録する。復元用の認証情報には対象バケットの読取権限、保存用には読取・書込権限を
使用する。コマンドラインに認証情報を記載する必要はない。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-r2.lock
mkdir -m 700 -p .catalog-data
.venv/bin/python -m denken3.catalog.backup history

# history で確認したチェックポイントを選択する。
checkpoint_id='<checkpoint-id>'
.venv/bin/python -m denken3.catalog.backup restore "$checkpoint_id" ".catalog-data/$checkpoint_id"
```

保存時に記録したアーカイブのSHA-256が別途ある場合は、復元に
`--sha256 "$archive_sha256"` を付けて照合できる。復元コマンドはダウンロード中に
アーカイブのSHA-256とサイズを確認し、全ファイルを一時領域へ展開する。
マニフェストとSQLite・全変換済みJSONのSHA-256を照合し、SQLiteの
`integrity_check`、`foreign_key_check`、科目・現行の件数を確認する。
検査がすべて成功すると、指定の新規ディレクトリに結果を配置する。復元先が
すでに存在する場合は、別のディレクトリ名で実行する。

コマンド出力の `database` がSQLiteのファイル名。既存のカタログCLIを使う際は
通常の開発依存もセットアップする。`stats` は起動時にDBを初期化するため、
検証済みの復元DBは保全し、Git管理外に作った検査用コピーに対して
`python -m denken3.catalog stats --db "$db_copy"` を実行する。復元した監査記録と照合キューを
読んで再開地点を確認する。新しい入力があるときだけ
[原典カタログの差分取込手順](README.md)を使う。

## 初回の統合チェックポイントを保存する

[初回チェックポイントの実測](#v31-初回チェックポイントの実測)を先に確認する。
保存前に、認証情報の更新と対象バケットへの権限、アーカイブの利用権限、
管理側の非公開設定を確認する。S3の一覧取得だけでは認証情報の更新や公開設定を確認できない。
下記の実地検証では、利用権限と非公開設定の確認に加え、ユーザーの明示指示により
当該保存に限って現行の認証情報を利用した。

```bash
set -e
umask 077
PY=.venv/bin/python
archive='/path/to/catalog-private-three-subjects-complete.tar.gz'
checkpoint_id='three-subjects-complete-2026-12-10'
expected_sha256='b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0'
test "$(wc -c < "$archive")" -eq 27501997 || exit 1
archive_sha256="$(sha256sum -- "$archive" | cut -d ' ' -f 1)"
test "$archive_sha256" = "$expected_sha256" || exit 1
"$PY" -m denken3.catalog.backup verify --initial "$archive"

# 保存前の全ファイル台帳。R2への書き込み前に34ファイルか確認する。
restore_root="$(mktemp -d)"
"$PY" - "$archive" "$restore_root" <<'PYTHON'
import json
from pathlib import Path
import sys
from denken3.catalog.checkpoint import extract_archive, sha256_file

archive, root = map(Path, sys.argv[1:])
source = root / "source"
source.mkdir(mode=0o700)
extract_archive(archive, source)
inventory = {p.relative_to(source).as_posix(): sha256_file(p)
             for p in source.rglob("*") if p.is_file()}
if len(inventory) != 34:
    sys.exit("初回アーカイブの全ファイル数が一致しません")
(root / "source-inventory.json").write_text(
    json.dumps(inventory, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
)
PYTHON
```

ここまでの検証結果を確認したうえで、書込条件が成立した時だけ次を実行する。
`save` が `saved` または `already_saved` を返し、出力のハッシュと件数がローカル実測と
一致したことを確認してから、独立測定したハッシュで復元する。

```bash
"$PY" -m denken3.catalog.backup history
"$PY" -m denken3.catalog.backup save --initial "$checkpoint_id" "$archive"
```

```bash
"$PY" -m denken3.catalog.backup restore --initial --sha256 "$archive_sha256" \
  "$checkpoint_id" "$restore_root/restored"
"$PY" -m denken3.catalog.backup history
```

`--initial` は3科目別の件数まで検証する。合計の期待値は22分野、2,460申告ページ、
1,182大問、1,413解答対象、7,065選択肢、1,391出題履歴。保存された圧縮ファイルは
検証した入力アーカイブと同じバイト列で、監査・照合用の付属ファイルも含む。
初回の実地検証では、検証済みの入力を別の一時ディレクトリにも展開し、
保存前の台帳と復元側の全相対パス・SHA-256を照合する。元アーカイブのSHA-256も再測定する。

```bash
"$PY" - "$restore_root" <<'PYTHON'
import json
from pathlib import Path
import sys
from denken3.catalog.checkpoint import sha256_file, verify_tree

root = Path(sys.argv[1])
expected = json.loads((root / "source-inventory.json").read_text())
restored = root / "restored"
actual = {p.relative_to(restored).as_posix(): sha256_file(p)
          for p in restored.rglob("*") if p.is_file()}
if len(expected) != 34 or len(actual) != 34 or expected != actual:
    sys.exit("復元した34ファイルのパスまたはSHA-256が一致しません")
print(json.dumps(verify_tree(restored, initial=True), ensure_ascii=False, indent=2))
print("全34ファイルが一致")
PYTHON
install -m 600 "$restore_root/restored/catalog.sqlite3" "$restore_root/catalog-inspection.sqlite3"
"$PY" -m denken3.catalog stats --db "$restore_root/catalog-inspection.sqlite3"
```

## 以降の版を保存する

チェックポイントには、ルートのSQLiteファイル1個、`checkpoint.json`、
`normalized/<document-id>.json` を全現行文書分含める。マニフェストには
`sqlite_sha256` と `documents` 配列を記録し、各要素に `document` と
`normalized_sha256` を含める。現行版の文書情報も記録できる。
更新後の私有ディレクトリに対して `manifest` コマンドで生成できる。
アーカイブの作成中はSQLiteと変換済みJSONへの書き込みを止めておく。

```bash
umask 077
metadata="$(mktemp -d)"
.venv/bin/python -m denken3.catalog.backup manifest "$working" > "$metadata/checkpoint.json"
tar -czf "$archive" -C "$working" theory.sqlite3 normalized -C "$metadata" checkpoint.json
.venv/bin/python -m denken3.catalog.backup save "$new_checkpoint_id" "$archive"
```

アーカイブには新しい出力ファイル名を指定し、`$working` には絶対パスを使う。
照合キューや監査結果を保全する場合は、権限を確認した該当ファイルを
`tar` の引数に追加する。ファイル名はアーカイブのルートからの相対パスを使う。
展開対象は通常ファイルとディレクトリで、リンク、特殊ファイル、SQLiteの
ジャーナル類、隠しパス、重複パスを拒否する。上限は圧縮時256 MiB、展開したtar全体
1 GiB、4,096エントリ。

履歴は `catalog/checkpoints/v1/<checkpoint-id>.tar.gz` に版ごとに保存する。
R2の条件付き作成により同じIDの上書きを防ぐ。同じID・同じバイト列での再実行は
保存済みとして扱う。同じIDで異なる内容を保存するときは新しいIDを選ぶ。
通信エラーはSDKの標準ポリシーで最大4回試行し、ダウンロード本文の切断や
読取タイムアウト時は先頭から再取得する。認証や整合性のエラーは診断を返して停止する。
バックアップ操作にオブジェクト削除は含まれない。

## 依存ライブラリ

`requirements-r2.lock` はPython 3.12用のホイールを版とSHA-256で固定する。
固定ホイールのメタデータおよび同梱のLICENSEを確認した。

| ライブラリ | ライセンス |
|---|---|
| boto3、botocore、s3transfer | Apache-2.0 |
| jmespath、six、urllib3 | MIT |
| python-dateutil | 同梱LICENSEにApache-2.0とBSD-3-Clause |

自動テストでは通常の開発依存と `requirements-r2.lock` の両方を導入して
`python -m pytest -q` を実行する。R2の保存・取得・再試行に関する回帰テストは
合成データとS3クライアントのテスト用実装で実行される。

## 2026-12-10の検証

指定ブランチの引き継ぎ点は `c5b1c3025aa3b8692fd12608f51adb6fce065025`。
既存139件と回帰テスト23件の計162件が合格。合成アーカイブを使った往復試験では、
別ディレクトリへの復元後に全ファイルの相対パスとSHA-256が一致した。
添付された `catalog-private-complete.tar.gz` は理論の旧チェックポイントだった。
SQLiteのSHA-256と変換済み9文書のハッシュは同梱マニフェストに一致。
SQLiteの整合性検査は `ok`、外部キー違反は0件。収録件数は理論のみの
9分野、1,014申告ページ、476大問、569解答対象、2,845選択肢、562出題履歴だった。
初回統合版としての検証は科目の不足を検出した。R2のチェックポイント履歴は
読み取りで確認済みで、取得結果は0件。実データの保存・復元検証は統合版の受領待ち。

| 送信先 | Cloud環境での結果 |
|---|---|
| e-Gov法令検索 `laws.e-gov.go.jp` | HTTP 200 |
| 電気技術者試験センター `www.shiken.or.jp` | 許可リストの制限でプロキシのCONNECTがHTTP 403 |
| 経済産業省 `www.meti.go.jp` | CONNECTはHTTP 200、ページ応答はHTTP 403 |

外部通信の確認は各サイトのトップページへのHTTPS GETで行った。

## v3.1 初回チェックポイントの実測

v3.1（2026-12-11 JST）の検証。実行用の分離チェックアウト開始点は
`job/source-catalog` の `e92b6022d7123c74dfaf33c051286b4e3009c8e3`。
3科目統合点 `c5b1c3025aa3b8692fd12608f51adb6fce065025` はその祖先。
正式原本のSHA-256は[補足仕様](../design/2026-12-11-v3.1-supplement.md)の記載と一致した。

| 項目 | 今回の結果 |
|---|---|
| Drive | `catalog-private-three-subjects-complete.tar.gz`、ID `1bQklWKnQwhJaBsFUNflEeT6q9PDwjVAF`、MIME `application/gzip`、メタデータの `shared=false` を確認。認証済みDriveコネクタのファイル参照から、ワークスペースのファイル取り込み機能で実バイト列を取得した。参照URLへCloudシェルから直接接続する経路はプロキシのCONNECTがHTTP 403。送信ポリシーは変更せず、連携のファイル取り込み機能で取得できた。 |
| 圧縮ファイル | 27,501,997バイト。SHA-256 `b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0`、補助MD5 `4328810efdedb3110e30df6ddaad292b`。期待値と一致。gzip識別子と既存コードによる安全展開を確認。検証前後の入力SHA-256は一致した。 |
| 展開 | 通常ファイル34件。相対パスとSHA-256の台帳はGit管理外で権限0600。別ディレクトリへの復元後、34件すべてでパスとSHA-256が一致。 |
| SQLite・変換済み文書 | `catalog.sqlite3` のSHA-256 `5829ab8528209fbf73cf7f50ceca3c22ef1027ce29d11e726b7c3293a682e59c` がマニフェストと一致。読み取り専用で `integrity_check=ok`、外部キー違反0。現行22文書のID・正規化ファイル・SHA-256が一致。 |
| 認証・利用権限 | 接続用の環境変数4項目が設定済み。利用者が個人学習用・非公開保存の利用権限を確認して書き込みを明示許可。今回に限り現行認証情報を継続利用する訂正指示を適用。認証更新は未確認。 |
| 非公開設定 | 管理APIを読み取り、S3の接続先と同一アカウントのバケット `denken3-private` で `r2.dev` 無効、カスタムドメイン0件を確認。公開、共有、アクセス設定を変更していない。 |
| R2保存 | `saved`。キーは `catalog/checkpoints/v1/three-subjects-complete-2026-12-10.tar.gz`。保存前の `history` は0件、保存後は対象IDが1件。保存時刻は `2026-12-10T19:17:56.859Z`（2026-12-11 04:17:56.859 JST）。`HeadObject` はHTTP 200で27,501,997バイト、SHA-256メタデータはローカル実測と一致。 |
| R2復元 | 同一Codex環境で新規ディレクトリへ復元。独立測定した圧縮SHA-256で読み戻しを照合し、全34ファイルと復元DBを検証。復元後の3科目集計と22文書のハッシュは保存前に一致。新規Codex環境から添付なしでの復元は未実施。 |
| 自動テスト | Linux x86_64、Python 3.12.14、SQLite 3.53.1（FTS5 trigram）、Chromium 156.0.8078.79。両lockをハッシュ検証付きで導入し、`PYTHONDONTWRITEBYTECODE=1 python -m pytest -q` で162合格、失敗・skip・xfail・未実行0、27.87秒。システムのanyioプラグインによるpytest非推奨警告1件。合成R2回帰とブラウザ試験を含む。Android実機、公式サイト・APIの再試験、実R2データ往復は別工程。 |

`save --initial` と `restore --initial --sha256` は既存の `e92b602` の実装を使用した。
既存オブジェクトの上書きや削除、意図的な衝突試験は行っていない。復元DBへ
`stats` を直接かけると初期化処理が書き込むため、検査用コピーだけを使用し、
復元DBのSHA-256が不変であることを再確認した。

### 科目別の実測集計

| 科目 | 文書 | 申告頁 | 大問 | 解答対象 | 選択肢 | 出題履歴候補 |
|---|---:|---:|---:|---:|---:|---:|
| 理論 | 9 | 1014 | 476 | 569 | 2845 | 562 |
| 電力 | 9 | 900 | 453 | 521 | 2605 | 529 |
| 法規 | 4 | 546 | 253 | 323 | 1615 | 300 |
| 合計 | 22 | 2460 | 1182 | 1413 | 7065 | 1391 |

元データとR2復元データでいずれも初回の期待値と一致した。復元側は読み取り専用検証と
検査用コピーへの `stats` の双方で確認した。申告頁は資料メタデータの合計、大問は親問題、解答対象は採点単位、
出題履歴は公式照合済み一意回数とは別の候補数。法規の大問は法令系47、技術基準・解釈系115、
電気施設管理64、旧年度B問題27。対象3科目と法規の書誌範囲は[補足仕様](../design/2026-12-11-v3.1-supplement.md#対象科目と母集団)を参照。

現行DBの大問1,182件はいずれも取込済み。構造検証済みは理論453/476、電力453/453、
法規253/253。専門検証済み・公式照合済み・本番可は各0件。原典照合や専門監査を
今回のファイル整合性検査で代替しない。記録済みの法規保留事項は[統合監査](law-complete-audit.md)に従う。

### 分野別の現行DB集計

文書IDはカタログの安定識別子。集計には現行revisionを使用した。

| 科目 | 分野 | 文書ID | 申告頁 | 大問 | 解答対象 | 選択肢 | 出題履歴候補 |
|---|---|---|---:|---:|---:|---:|---:|
| 理論 | 三相交流 | `6abeb3057b162f50e55693af5e5bd8e64361283e4da77f8e6b85e895360c5e7a` | 59 | 26 | 43 | 215 | 31 |
| 理論 | 単相交流 | `9c1cd6d3adf2e2aaca6223e581d51a94623eadf60c112c3d94a81647a216057c` | 141 | 72 | 78 | 390 | 85 |
| 理論 | 直流回路 | `b9c7fcf2b75922c19dafb1c77d185a973c4c2d480f43fadbe4f82b6730413cfa` | 144 | 72 | 77 | 385 | 88 |
| 理論 | 過渡現象 | `ebdf51d75b2a487b2cfc3a0132d982eea23d3a610840791ea099c3cea5ae9809` | 38 | 19 | 20 | 100 | 20 |
| 理論 | 電子回路 | `780fb8d86bd7719648f4ba9b6e483c94220dc92fb7c2cd237dd58e04e5936c39` | 155 | 58 | 83 | 415 | 64 |
| 理論 | 電子理論 | `6140c2ba3edfc0deac18ea6245b345babc8c290f7da8ff39de54869f3ce5769b` | 97 | 46 | 46 | 230 | 57 |
| 理論 | 電気計測 | `d72ff497cfdc5b682b77d7d5c23c53f309ea941b8b5ab0e723c2ed7900f4fb8b` | 115 | 51 | 72 | 360 | 55 |
| 理論 | 電磁気 | `fa38b69f4a2b01ac11ff96fa116b3468c0d36f2e181d347763289a1ec116359b` | 111 | 56 | 58 | 290 | 68 |
| 理論 | 静電気 | `54375571fb239e6eb889af0e5881480e5139415535658e6df1b4eeb1b0ab7138` | 154 | 76 | 92 | 460 | 94 |
| 電力 | 原子力発電 | `f877cba4088d0d1127545e9c5669fbec0d3ec8dcf62079fc236d228ecff68e47` | 56 | 29 | 29 | 145 | 33 |
| 電力 | 地中送電 | `3bcd1f112080b874b3a8fefde7601f40053ad6c9487279b4cbd91fcdd8663120` | 62 | 30 | 31 | 155 | 35 |
| 電力 | 変電設備 | `f6ee021daf08534b88306f07f52db220052bb4a6dd9bf77dcf5a4c6d1ebbcf3f` | 134 | 67 | 76 | 380 | 82 |
| 電力 | 新エネルギー | `b7d702de62fd6a17d87e6cf45bad9c8978a08194c98aad785739898c1348a7f8` | 44 | 22 | 22 | 110 | 26 |
| 電力 | 水力発電 | `e2e98ac34decfddef8e4d4c801240ab1b04bc20be9468e6f803798225ea80b49` | 86 | 44 | 51 | 255 | 50 |
| 電力 | 汽力発電 | `dcefd6533e3bc116bb5e004142c205ff40686b01dcf66047fce453e6e6500dc8` | 146 | 73 | 92 | 460 | 82 |
| 電力 | 送電 | `74e6958eb6a5a788bddd22593939dd711724bc592b7b8cb76166fa56f77b1d06` | 158 | 80 | 91 | 455 | 96 |
| 電力 | 配電 | `6475fff0508a260d59307c0745db84d3f9801320f61e65de291a351f8d039d89` | 154 | 77 | 98 | 490 | 91 |
| 電力 | 電気材料 | `4687c7f0be5819159b3976d7a0296b4644b145863e8cbda66a9e8ace454adf20` | 60 | 31 | 31 | 155 | 34 |
| 法規 | B問題 | `1691f0b04d591f2e0d51e1eecc979f584078ccf5fb0c8665f6233ab7ca89084e` | 31 | 27 | 44 | 220 | 27 |
| 法規 | 技術基準・解釈系 | `aec1a92068f86d2b499d882bbd9cd040638271b21998ff1629e7786918e02a30` | 246 | 115 | 118 | 590 | 140 |
| 法規 | 法令系 | `5b8b5c33170e000de3178a9e5d3df5a68fc16444d94f26667662f193134faf56` | 96 | 47 | 47 | 235 | 57 |
| 法規 | 電気施設管理 | `7f206ea3cf8282ff192ecbc8eae43370bfe0c1371b47d4254bf4659517f6102d` | 173 | 64 | 114 | 570 | 76 |

### 再開

次のタスクへは次の指示で再開できる。

> job/source-catalog の最新版から AGENTS.md、正式原本、v3.1補足と次期計画を読み、
> R2運用記録に従い、新規Codex環境から `three-subjects-complete-2026-12-10` を
> 記録済みSHA-256で復元し、SQLite、22文書と科目別集計を確認してください。
> 原典の再取込、公開、mainマージは不要です。検証後は指定されたWaveから再開してください。

新規環境での受入試験には、対象バケットの読取権限を持つ上記4変数と両lockを用意する。
`history` で初回IDとバイト数を確認し、ブランチのルートから次を実行する。

```bash
set -e
umask 077
PY=.venv/bin/python
checkpoint_id='three-subjects-complete-2026-12-10'
archive_sha256='b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0'
mkdir -m 700 -p .catalog-data
"$PY" -m denken3.catalog.backup history
restore_root="$(mktemp -d .catalog-data/initial-verify.XXXXXXXX)"
"$PY" -m denken3.catalog.backup restore --initial --sha256 "$archive_sha256" \
  "$checkpoint_id" "$restore_root/restored"
install -m 600 "$restore_root/restored/catalog.sqlite3" "$restore_root/catalog-inspection.sqlite3"
"$PY" -m denken3.catalog stats --db "$restore_root/catalog-inspection.sqlite3"
```

## 新規Codex環境での復元受入試験

2026-12-10 UTC（2026-12-11 JST）に**合格**。GitHubで
`job/source-catalog` の先端が `0c28d675d533b65835a777f46c64e73f64f4d7dc`
であることを確認し、新規Codex Cloudインスタンスの分離作業ツリーで試験した。
`AGENTS.md`、正式原本v3.0、v3.1補足仕様、次期Wave計画、本運用記録を確認した。
正式原本のSHA-256はv3.1補足仕様の記載と一致した。

| 確認項目 | 実測結果 |
|---|---|
| 実行環境と依存 | Linux x86_64、Python 3.12.14、SQLite 3.53.1（FTS5 trigram）、Chromium 156.0.8078.79。新規 `.venv` に `setup-phase0.sh` で通常依存25件を、`requirements-r2.lock` でR2依存7件を導入。両方ともハッシュ検証付きのホイールのみを使用し、導入後の `pip check` は成功。 |
| R2取得と復元 | 環境設定済みの4変数を使い、既存CLIの `history` で `three-subjects-complete-2026-12-10`（27,501,997バイト）を確認した。上記の `restore --initial --sha256` で新規ディレクトリに復元し、ダウンロード実測のSHA-256は指定値 `b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0` と一致した。 |
| 復元ファイル | 通常ファイル34件。ルートの12件（SQLite、マニフェスト、集計・監査・照合用ファイル等）と、マニフェストに列挙された正規化JSON 22件の存在を確認した。全34件の相対パスと復元後のハッシュ台帳をGit管理外に保存した。 |
| SQLiteと22文書 | 復元先を読み取り専用で再検査し、`integrity_check=ok`、`foreign_key_check` 0件、スキーマ版1を確認した。SQLiteのSHA-256は `5829ab8528209fbf73cf7f50ceca3c22ef1027ce29d11e726b7c3293a682e59c`。DBと正規化JSON 22件すべてのSHA-256が同梱マニフェストと一致した。 |
| カタログCLI | DBの検査用コピーで `stats` を実行し、全22行が同梱の `stats.json` と一致した。理論の出題回コード `H22-B15`、短語「抵抗」、電力の「インピーダンス」、法規の「電気工作物」を科目指定で `search` し、各結果の先頭を `show` で取得した。`show --production` でこれらの項目が除外されることと、CLI実行後も復元した全34ファイルのSHA-256が実行前と一致することを確認した。 |
| 既存テスト | `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -r a` は162件合格、27.23秒。失敗・スキップ・xfail・警告は0件。既存のR2回帰テストとPlaywrightブラウザ試験を含む。 |

現行revisionを対象に、読み取り専用の復元検証と検査用コピーの `stats` の双方で
以下の科目別件数を確認した。科目・分野の重複を除いた組は22件だった。

| 科目 | 分野 | 申告頁 | 大問 | 解答対象 | 選択肢 | 出題履歴候補 |
|---|---:|---:|---:|---:|---:|---:|
| 理論 | 9 | 1,014 | 476 | 569 | 2,845 | 562 |
| 電力 | 9 | 900 | 453 | 521 | 2,605 | 529 |
| 法規 | 4 | 546 | 253 | 323 | 1,615 | 300 |
| 合計 | 22 | 2,460 | 1,182 | 1,413 | 7,065 | 1,391 |

データの取得元は非公開R2のみ。添付ファイル、Drive、既存ローカルデータを使用せず、
原典の再解析、R2への書き込み、認証情報の再発行は実施していない。今回の完了点は
復元受入試験。Wave 0の実装は次の指示から開始する。
