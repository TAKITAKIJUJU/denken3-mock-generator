# Astra 専門開発・隔離チェックポイント

基準 9557de839fc04d1cafe0617aec8b789ff9026c09。work が既存のため専用枝 astra/specialist-20261219。安全点は各節の直前 SHA と本ファイルを含むコミット（git log -1 --format=%H -- RESUME.md）。公開・正式承認・本番投入なし。main、ペース枝、正式DB、本人履歴、共有、DNS変更なし。非公開入力・成果・個別解答は Git 外。

## E1a 境界（直前は基準）
- 起動・Day1・追補・先行・旧統合・C30固定資産・DBアーカイブ照合。私有コピーは ../launch、DB は immutable。venv で requirements.lock のハッシュ固定インストール、online で npm ci --ignore-scripts、W5 check_env 必須PASS。Python 3.12.14、mpmath 1.3.0、Node 24.22.3、Miniflare 4.20260730.0。IR入口は PYTHONPATH=tools/bank-foundation を指定。
- Day1入口3件のNode 9、Python 62 PASS。C30 reference_check 成功。別cloneでW3 READMEのbundle手順、旧8e32c9afの reproduce.py old で両経路の誤受理再現。0f72bd4c で kernel.sha256 一致、new は誤受理を拒否。display_controls.py の端点・特異・陰性対照、test_slice.py 26、isolated.test.mjs 3 PASS（合成、CLOUDFLARE_CF_FETCH_ENABLED=false）。
- W3 は固定版での区間検算に限定採用。旧版不採用。合成の選択肢・説明・承認は移植しない。S4再実行・開鍵なし。既往表示32/32、MNA23/27、IR桁範囲差4 HOLD、対象外21未実行。拡張の根拠なし。新規候補・承認・登録0。次は未知容量を補わず共振制約で解く専用族、表示検算、隔離登録。

## E1b 専用ソルバ（直前 dfb9d4d）
- tools/specialist/resonance.py は巻線抵抗を含む単相直列共振の逆算に限定。既存閉鎖IRの型・端子を検証し、複素MNAで共振制約を解く。容量は未知のまま。丸めはπ上下界の有理数で証明。端点試験で仮の桁不足を検出、整数平方根に修正。
- python -m pytest -q tools/specialist → 13 PASS。C30保存版の公式問題と解答を照合。私有 ../launch/pack に直列共振改変1、自作直列電流1を生成。検算・隔離登録・承認はまだ0。次は表示独立検算の凍結を待ち比較。改変は既存v2、自作はoriginal-practice-v1を使用。
