# denken3-mock-generator

電験三種オリジナル模試自動生成システム。Phase 0 の成果物は非学習用の技術試作です。

## 実行と再開

監査済みの Codex Cloud 公開環境を選び、リポジトリのルートで実行します。依存は
`requirements.lock` のホイールハッシュで検証します。対応する環境は Linux x86_64、
Python 3.12、SQLite FTS5 trigram、システム Chromium です。

```bash
bash setup-phase0.sh
.venv/bin/python -m pytest -q
.venv/bin/python -m denken3 demo
.venv/bin/python -m denken3 resume
```

`demo` はレシピ2問、作問 JSON 2問、棄却確認1問を `jobs/phase0/staging/` に
用意します。`resume` は `state.json` とローカルの検証結果を読み、必要な問題から
再開します。新しい作問は Codex または人が JSON を用意し、`python -m denken3 verify`
で診断を取得します。入力の修正には新しい問題 revision、固定試作の変更には別の模試ID
を使います。新しい試行には `--job` と `--output` で別のディレクトリを選べます。

- [単一HTML](output/phase0-r1.html) と [固定構成・成果物ハッシュ](output/phase0-r1.json)
- [ブラインド監査用HTML](output/phase0-r1-blind.html)
- [仕様適合性、検証結果、再開条件](docs/phase0-verification.md)

## ローカル原典

`python -m denken3 extract --help` で使用法を確認できます。PDFを手元で読み、
ページ番号・SHA-256・抽出座標・必要なページ画像を記録します。抽出結果は確認待ちとして
保存され、この状態を終了コード1で返します。構造化した出題回は `index` で登録し、
`search` から検索します。所有PDFや未照合の出典を作問バンクに入れないでください。

## 配信基盤の開発前提

将来の Cloudflare 配信基盤で使用する独自ドメインは `tshr-admin.com`。
