# 固定版からのクリーン再構築（12月14日追補）

以前のHOLDは公式配布物がないことを意味しなかった。PyPIの版別JSONから `requirements.lock` 各行のSHA-256と一致する互換wheelだけを取得し、実バイトを照合した。最初に止まった annotated-types 0.8.0 を含む。ライブラリ版・ロック・既存作問環境・本番Workerは変更していない。

`evidence/pypi-wheelhouse.json` は取得元・版・ハッシュ・サイズの記録で、wheelや元教材は含まない。Linux x86-64/glibcを対象とし、ARM/Android/macOSの再構築を保証しない。

1. Python/Nodeを固定し、`python stage-pypi-wheelhouse.py REPO/requirements.lock WHEELHOUSE` で公式配布元から取得する。初回の取得にだけネットワーク、`curl`、`packaging` が必要。
2. `rebuild-offline.sh REPO ABS_NEW_TARGET WHEELHOUSE NPM_CACHE` を使用。インストールはPyPIに接続せず、全wheelのハッシュを強制。npmは固定キャッシュを使い、インストール時のライフサイクルスクリプトを無効化。
3. 完了判定は `.environment-ready`。`evidence/clean-rebuild-result.txt` が現在の実行記録。旧 `clean-python-hold.txt` は当時の記録。

この完了は環境再現の確認であり、教材承認・独立検算の高度化・Android実機検証や本番反映とは無関係。
