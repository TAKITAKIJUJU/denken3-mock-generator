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
通常の開発依存もセットアップし、復元したSQLiteに対して
`python -m denken3.catalog stats --db "$db"` を実行する。復元した監査記録と照合キューを
読んで再開地点を確認する。新しい入力があるときだけ
[原典カタログの差分取込手順](README.md)を使う。

## 初回の統合チェックポイントを保存する

```bash
archive='/path/to/catalog-private-three-subjects-complete.tar.gz'
checkpoint_id='three-subjects-complete-2026-12-10'
.venv/bin/python -m denken3.catalog.backup verify --initial "$archive"
.venv/bin/python -m denken3.catalog.backup save --initial "$checkpoint_id" "$archive"

# 別の一時ディレクトリに読み戻す。保存時に出力された archive_sha256 を指定する。
restore_root="$(mktemp -d)"
.venv/bin/python -m denken3.catalog.backup restore --initial --sha256 "$archive_sha256" \
  "$checkpoint_id" "$restore_root/restored"
```

`--initial` は3科目別の件数まで検証する。合計の期待値は22分野、2,460申告ページ、
1,182大問、1,413解答対象、7,065選択肢、1,391出題履歴。保存された圧縮ファイルは
検証した入力アーカイブと同じバイト列で、監査・照合用の付属ファイルも含む。
初回の実地検証では、検証済みの入力を別の一時ディレクトリにも展開し、
両ツリーの相対パスと全ファイルのSHA-256を照合する。

```bash
.venv/bin/python - "$archive" "$restore_root" <<'PY'
from pathlib import Path
import sys
from denken3.catalog.checkpoint import extract_archive, sha256_file

archive, root = map(Path, sys.argv[1:])
source = root / "source"
source.mkdir(mode=0o700)
extract_archive(archive, source)

def inventory(directory):
    return {path.relative_to(directory): sha256_file(path)
            for path in directory.rglob("*") if path.is_file()}

expected = inventory(source)
if expected != inventory(root / "restored"):
    sys.exit("復元したファイルのパスまたはSHA-256が一致しません")
print(f"全{len(expected)}ファイルが一致")
PY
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
