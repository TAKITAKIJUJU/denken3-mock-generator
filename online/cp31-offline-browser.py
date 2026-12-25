"""CP31 STEP 4/5 Chromium 360x780 white-background offline past-exam & reconnect sync E2E verification."""
import json
import os
import subprocess
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

REPO = Path(__file__).resolve().parents[1]


def main():
    proc = subprocess.Popen(
        ["node", str(REPO / "online" / "cp31-sync-server.mjs")],
        cwd=str(REPO),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready_line = proc.stdout.readline().strip()
        assert ready_line, f"server failed to start: {proc.stderr.read()}"
        info = json.loads(ready_line)
        base = f"https://127.0.0.1:{info['port']}"
        results = {"viewport": "360x780", "color_scheme": "light", "checks": []}

        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=os.environ.get("CHROMIUM","/usr/bin/google-chrome"),
                headless=True,
                args=[
                    "--no-sandbox",
                    "--ignore-certificate-errors",
                    f"--unsafely-treat-insecure-origin-as-secure={base}",
                ],
            )

            # Context B (Moto g53j): allows Service Worker registration!
            ctx_b = browser.new_context(
                viewport={"width": 360, "height": 780},
                color_scheme="light",
                is_mobile=True,
                has_touch=True,
                ignore_https_errors=True,
            )
            page_b = ctx_b.new_page()
            b_page_errors = []
            page_b.on("pageerror", lambda e: b_page_errors.append(str(e)))

            # 1. PIN login on Context B
            page_b.goto(f"{base}/private-login", wait_until="networkidle")
            page_b.fill("#private", info["loginPin"])
            page_b.click("button[type='submit']")
            page_b.wait_for_selector("[data-offline-bar='true']", timeout=15000)

            # Wait (bounded 10s) for SW to activate and cache the owner HTML shell
            sw_ok = page_b.evaluate("""async () => {
              const res = await Promise.race([
                navigator.serviceWorker.ready.then(reg => Boolean(reg && reg.active)),
                new Promise(r => setTimeout(() => r(false), 10000)),
              ]);
              return res;
            }""")
            assert sw_ok, "Service Worker failed to activate within 10s"
            # Trigger one online reload so SW fetch handler caches "/" cleanly
            page_b.reload(wait_until="networkidle")
            page_b.wait_for_selector("[data-offline-bar='true']", timeout=15000)
            results["checks"].append({"name": "sw_activated_and_shell_cached", "pass": True})

            # 2. Download Sitting 1 (理論 2026年度上期) ONLY; keep Sitting 2 (2025年度下期) uncached!
            page_b.locator("[data-offline-bar='true'] button", has_text="オフライン管理").click()
            page_b.wait_for_selector(".offline-item", timeout=10000)
            page_b.locator(".offline-item", has_text="理論 2026年度上期").locator("button", has_text="取得").click()
            expect(page_b.locator(".offline-item", has_text="理論 2026年度上期").locator(".offline-badge")).to_have_text("取得済", timeout=15000)
            # Close dialog
            page_b.locator("dialog button", has_text="閉じる").click()
            expect(page_b.locator("[data-offline-bar='true']")).to_contain_text("1 / 2回 取得済", timeout=10000)
            results["checks"].append({"name": "selective_sitting_download_indexeddb", "pass": True})

            # 3. Go OFFLINE -> reload page -> SW serves cached owner shell & honest offline shelf!
            ctx_b.set_offline(True)
            page_b.reload(wait_until="domcontentloaded")
            page_b.wait_for_selector("[data-offline-shelf='true']", timeout=15000)
            # Sitting 1 is available; Sitting 2 is honestly marked unavailable & disabled!
            expect(page_b.locator("[data-offline-sitting='10001']")).to_have_attribute("data-offline-available", "true")
            expect(page_b.locator("[data-offline-sitting='10002']")).to_have_attribute("data-offline-available", "false")
            expect(page_b.locator("[data-offline-sitting='10002'] button")).to_be_disabled()
            overflow_offline = page_b.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not overflow_offline, "horizontal overflow on offline shelf at 360px"
            results["checks"].append({"name": "offline_reload_sw_shell_and_honest_availability", "pass": True})

            # 4. Take Sitting 1 COMPLETELY OFFLINE, answer Q1 & Q2, submit -> 100/100 local grade + pending queue!
            page_b.locator("[data-offline-sitting='10001'] button", has_text="オフライン開始").click()
            page_b.wait_for_selector("input[type='radio']", timeout=15000)
            page_b.locator("input[type='radio']").nth(1).check()
            page_b.locator("button", has_text="次へ").click()
            page_b.wait_for_selector("input[type='radio']", timeout=10000)
            page_b.locator("input[type='radio']").nth(1).check()
            page_b.locator("button", has_text="終了確認へ").click()
            page_b.locator("button", has_text="提出して採点").click()
            page_b.wait_for_selector("text=100 / 100点", timeout=15000)
            pending_raw = page_b.evaluate("() => localStorage.getItem('denken3.cbt.offlinePending.v1')")
            assert pending_raw and '"score":100' in pending_raw, f"missing durable offline pending result: {pending_raw}"
            results["checks"].append({"name": "offline_exam_local_grade_100_and_durable_queue", "pass": True})

            # 5. Simulate browser restart while STILL OFFLINE -> pending result MUST survive!
            page_b.reload(wait_until="domcontentloaded")
            page_b.wait_for_selector("[data-sync-banner='offline-pending']", timeout=15000)
            results["checks"].append({"name": "offline_pending_survives_reload_while_offline", "pass": True})
            # Clearing cached study materials must not discard an unsynchronized result.
            before_clear=page_b.evaluate("() => localStorage.getItem('denken3.cbt.offlinePending.v1')")
            page_b.evaluate("async () => {await clearOfflinePastPacks({keepPending:true});}")
            assert page_b.evaluate("() => localStorage.getItem('denken3.cbt.offlinePending.v1')")==before_clear
            results["checks"].append({"name":"cache_clear_preserves_pending_result", "pass":True})

            # 6. Go BACK ONLINE -> window "online" event automatically triggers reconnect sync & clears queue ONLY after server 200 ACK!
            ctx_b.set_offline(False)
            expect(page_b.locator("[data-sync-banner='offline-pending']")).to_have_count(0, timeout=15000)
            page_b.wait_for_selector("[data-offline-bar='true']", timeout=15000)
            pending_after = page_b.evaluate("() => localStorage.getItem('denken3.cbt.offlinePending.v1')")
            assert pending_after is None, f"offline pending should be cleared after server ACK, got: {pending_after}"
            results["checks"].append({"name": "reconnect_auto_sync_confirms_and_clears_queue", "pass": True})

            # 6b. Test cache clear boundary: clear cached packs & SW shell cleanly (rollback/purge verification)
            page_b.locator("[data-offline-bar='true'] button", has_text="オフライン管理").click()
            page_b.locator("dialog button", has_text="教材キャッシュを削除").click()
            expect(page_b.locator("dialog")).to_contain_text("取得済: 0 / 2回", timeout=10000)
            page_b.locator("dialog button", has_text="閉じる").click()
            results["checks"].append({"name": "cache_purge_and_sw_shell_rollback_clean", "pass": True})

            # 7. Verify Context A (AQUOS R6, canonical shared owner) immediately sees Context B's offline 100/100 result!
            ctx_a = browser.new_context(
                viewport={"width": 360, "height": 780},
                color_scheme="light",
                is_mobile=True,
                has_touch=True,
                ignore_https_errors=True,
            )
            ctx_a.add_cookies([
                {"name": "__Host-cbt_private", "value": info["sessionToken"], "url": base, "secure": True, "httpOnly": True, "sameSite": "Strict"},
                {"name": "__Host-cbt_session", "value": info["history"], "url": base, "secure": True, "httpOnly": True, "sameSite": "Strict"},
            ])
            page_a = ctx_a.new_page()
            a_page_errors = []
            page_a.on("pageerror", lambda e: a_page_errors.append(str(e)))
            page_a.goto(f"{base}/", wait_until="networkidle")
            page_a.wait_for_selector("text=100", timeout=15000)
            body_a = page_a.locator("body").inner_text()
            assert "100" in body_a and "/ 100点" in body_a, f"Device A did not receive Device B offline score: {body_a[:400]}"
            bg_a = page_a.evaluate("() => getComputedStyle(document.body).backgroundColor")
            assert not b_page_errors, f"Device B pageerrors: {b_page_errors}"
            assert not a_page_errors, f"Device A pageerrors: {a_page_errors}"
            results["checks"].append({"name": "cross_device_sees_synced_offline_score", "pass": True})
            results["bg_color"] = bg_a
            results["page_errors"] = {"device_b": b_page_errors, "device_a": a_page_errors}
            # Owner shell previously cached, then owner authentication is removed in this synthetic test.
            # An online public/login response must strip the old owner shell before network failure.
            page_a.reload(wait_until="networkidle")
            page_a.evaluate("async () => {await navigator.serviceWorker.ready;}")
            page_a.reload(wait_until="networkidle")
            ctx_a.clear_cookies()
            page_a.reload(wait_until="networkidle")
            ctx_a.set_offline(True)
            response=page_a.reload(wait_until="domcontentloaded")
            assert response is not None and response.status==503
            assert page_a.locator("[data-offline-shelf='true']").count()==0
            results["checks"].append({"name":"online_unauthenticated_response_purges_owner_shell", "pass":True})
            browser.close()

        print(json.dumps(results, ensure_ascii=False, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
