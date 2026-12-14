# P0-A 追補：固定検算器の実行境界

**限定 PASS** — Linux x86-64 6.18.64 / Python 3.12.16（既存固定環境）、固定・信頼済みエントリと合成カナリアに限る。旧記録は [限定監査](p0-audit-20261214.md)。基準 e4b018b818c72e152e9380c44d167292870a092f。基盤だけの差分で本番には接続しない。

## 再現と修正

1. 基準の `python -B -m unittest -v stage2.production.test_isolated_runner.IsolatedRunnerTests.test_forced_stop_descendants_and_abnormal_exit` は当環境の通常親では PASS。親による回収に依存する。専用 Python で一時的に子の孤児を引き取る観測者を置くと **同じテストのまま** 期待 TIMEOUT/wall_deadline に対し HOLD/orphan_not_reaped を再現。退出を待った後、親が引き取ったプロセスは Z、si_code=2、si_status=9、PGID リーダーではない。引き取り後 waitpid で回収し ECHILD 確認。生存継続の証拠ではない。前回の監査ホストそのものは未観測。
2. 旧 killpg は監督役 unshare と PID 名前空間の init を同時に失わせる。PGID の存在照会はゾンビも含み、別セッションの子孫の回収を証明できない。新方式は名前空間 PID 1 の pidfd を実行ごとに専用ソケットで受け取る。期限時はそのハンドルだけを停止対象とし、unshare を残して wait させる。PID 名前空間の終了で子孫が停止し、外から pidfd の POLLIN（終了）と POLLHUP（回収）、さらに unshare の wait を別々に照合。証明不足は HOLD。起動自体の失敗・後処理期限切れも成功にはしない。
3. 新しい独立テストでは二重 fork・setsid 後の孫だけに出力ファイルのプロセス別ロックを保持させた。停止信号直前に競合、停止後にロック取得可能。外側の専用 subreaper に生存子もゾンビもなく ECHILD。追加テストの専用観測者以外でプロセス全体の subreaper 設定は変更しない。

再現用（独立した使い捨て環境で旧版と修正版の各 `tools/bank-foundation` から実行）：

```sh
timeout 12 python -B - <<'PY'
import ctypes, os, sys, unittest
from stage2.production.test_isolated_runner import IsolatedRunnerTests
if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0): sys.exit("HOLD")
test = IsolatedRunnerTests("test_forced_stop_descendants_and_abnormal_exit")
result = unittest.TextTestRunner().run(test)
while True:
    try:
        state = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError:
        print("ECHILD")
        break
    if state is None: sys.exit("HOLD live descendant")
    print("adopted", state.si_code, state.si_status)
    os.waitpid(state.si_pid, 0)
sys.exit(not result.wasSuccessful())
PY
```

## 制限と試験

- 起動時、各ソフト・ハード上限を引き上げず設定し両方を readback。5 件完全一致の実測受領がなければ GO を返さず検算器の fork/exec を許可しない。制御 FD は検算器へ渡さない。能力一覧の旧名 `IsolationCapabilities.enforced_rlimits` は存在情報のみ、実証は毎回の `RunOutcome.enforced_limits` と `applied_rlimits`。子からも確認した合成例：CORE=0、FSIZE=524288 bytes、CPU=3 秒、NOFILE=32、AS=100663296 bytes。CPU の実際の飽和・停止タイミングまでは未測定。
- 元の `python -B -m unittest -v stage2.production.test_isolated_runner stage2.production.test_evidence_purpose` は修正後 10/10 PASS（6 + 4、スキップなし、証跡側は監査基準版）。異常終了後半も到達、タイムアウト・出力超過・メモリ超過、秘密/ブラインド、隔離・通信拒否、旧形式と証跡の既存検査を含む。独立観測者で元テストも PASS、ECHILD。追加の test_private_reaper_double_fork / test_child_limit_readback_and_aggregate_hold / test_missing_limit_refuses_before_exec が別途 3/3 PASS。制限失敗は setrlimit 例外の注入と不完全な受領の注入を別々に確認、実ホストの制限を破壊する試験なし。最新統合後の試験は引継ぎ記録を優先。
- **HOLD**：プロセス群全体の集約 CPU・メモリ・PID 数、専用 seccomp、未信頼コード、数学的・専門的独立性。未信頼コードは拒否。PID 名前空間・pivot・pidfd 等の必要能力なしでは明示 opt-out でも非隔離へ落とさない。一般の Python 同一プロセス用アダプタは隔離証明にならない。正式承認不可。
