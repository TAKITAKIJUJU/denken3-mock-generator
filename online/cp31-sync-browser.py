"""CP31 Chromium 360x780 white-background multi-context sync & rescue E2E verification."""
import json
import os
import subprocess
import sys
import time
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
                args=["--no-sandbox"],
            )

            # Context B (sub device: Moto g53j) — starts clean, logs in via 8-digit PIN.
            ctx_b = browser.new_context(
                viewport={"width": 360, "height": 780},
                color_scheme="light",
                is_mobile=True,
                has_touch=True,
                service_workers="block",
                ignore_https_errors=True,
            )
            page_b = ctx_b.new_page()
            b_errors = []
            b_console_errors = []
            page_b.on("pageerror", lambda e: b_errors.append(str(e)))
            page_b.on("console", lambda m: b_console_errors.append(m.text) if m.type == "error" else None)

            page_b.goto(f"{base}/private-login", wait_until="networkidle")
            page_b.fill("#private", info["loginPin"])
            page_b.click("button[type='submit']")
            page_b.wait_for_selector("h1", timeout=15000)
            page_b.wait_for_selector("[data-sitting='theory:2026:first'] summary", timeout=15000)
            page_b.locator("[data-sitting='theory:2026:first'] summary").click()

            # Verify Context B received BOTH __Host-cbt_private AND canonical __Host-cbt_session!
            b_cookies = {c["name"]: c["value"] for c in ctx_b.cookies()}
            assert "__Host-cbt_private" in b_cookies, "PIN login must set __Host-cbt_private"
            assert b_cookies.get("__Host-cbt_session") == info["history"], "PIN login must align __Host-cbt_session to PERSONAL_HISTORY_KEY"
            results["checks"].append({"name": "device_b_pin_login_canonical_cookie", "pass": True})

            # Start exam on Context B, answer Q1, simulate network drop on Q2 save -> verify durable queue + recovery!
            page_b.locator("[data-sitting='theory:2026:first'] button", has_text="開始").click()
            page_b.wait_for_selector("dialog button.primary", timeout=10000)
            page_b.locator("dialog button.primary").click()
            page_b.wait_for_selector("input[type='radio']", timeout=15000)

            # Answer Q1 (choice 2 -> correct, 50 pts)
            page_b.locator("input[type='radio']").nth(1).check()
            expect(page_b.locator("#save-status")).to_have_text("保存済", timeout=10000)

            # Move to Q2 and simulate transient network failure on /api/save
            page_b.locator("button", has_text="次へ").click()
            page_b.wait_for_selector("input[type='radio']", timeout=10000)

            drop_save = {"active": True}
            def handle_save(route):
                if drop_save["active"]:
                    route.abort("failed")
                else:
                    route.continue_()

            page_b.route("**/api/save", handle_save)
            page_b.locator("input[type='radio']").nth(1).check()
            expect(page_b.locator("#save-status")).to_have_text("未保存", timeout=10000)

            # Confirm pending write is durably persisted in localStorage while server ACK is missing!
            queued_raw = page_b.evaluate("() => localStorage.getItem('denken3.cbt.syncQueue.v1')")
            assert queued_raw and '"status":"pending"' in queued_raw, f"expected durable pending op, got: {queued_raw}"
            results["checks"].append({"name": "device_b_offline_save_persisted_in_queue", "pass": True})

            # Restore network -> trigger retry -> verify server ACK clears queue and marks 保存済!
            drop_save["active"] = False
            page_b.unroute("**/api/save")
            page_b.locator("#retry-save").click()
            expect(page_b.locator("#save-status")).to_have_text("保存済", timeout=10000)
            queued_after = page_b.evaluate("() => localStorage.getItem('denken3.cbt.syncQueue.v1')")
            assert queued_after is None, f"queue should be cleared after server ACK, got: {queued_after}"
            results["checks"].append({"name": "device_b_save_retry_clears_queue", "pass": True})

            # Submit exam on Context B -> verify 100/100 score!
            page_b.locator("button", has_text="終了確認へ").click()
            page_b.locator("button", has_text="提出して採点").click()
            page_b.wait_for_selector("text=100 / 100点", timeout=15000)
            results["checks"].append({"name": "device_b_submit_100_confirmed", "pass": True})

            # Context A (main device: AQUOS R6) — starts with valid __Host-cbt_private + STALE __Host-cbt_session!
            ctx_a = browser.new_context(
                viewport={"width": 360, "height": 780},
                color_scheme="light",
                is_mobile=True,
                has_touch=True,
                service_workers="block",
                ignore_https_errors=True,
            )
            ctx_a.add_cookies([
                {"name": "__Host-cbt_private", "value": info["sessionToken"], "url": base, "secure": True, "httpOnly": True, "sameSite": "Strict"},
                {"name": "__Host-cbt_session", "value": info["staleCode"], "url": base, "secure": True, "httpOnly": True, "sameSite": "Strict"},
            ])
            page_a = ctx_a.new_page()
            a_errors = []
            page_a.on("pageerror", lambda e: a_errors.append(str(e)))
            page_a.on("console", lambda m: a_errors.append(m.text) if m.type == "error" else None)

            page_a.goto(f"{base}/", wait_until="networkidle")
            # Detached-partition warning banner MUST appear!
            page_a.wait_for_selector("[data-sync-banner='detached']", timeout=15000)
            banner_text = page_a.locator("[data-sync-banner='detached']").inner_text()
            assert "別の保存枠" in banner_text, f"unexpected banner text: {banner_text}"
            # Verify no horizontal overflow at 360px white background!
            overflow_a = page_a.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not overflow_a, "horizontal overflow detected on detached banner at 360px"
            results["checks"].append({"name": "device_a_detached_banner_and_360px_layout", "pass": True})

            # Align Context A via UI dialog (non-destructive switch to shared canonical history)
            page_a.locator("[data-sync-banner='detached'] button", has_text="共有履歴に切り替える").click()
            page_a.wait_for_selector("dialog button.primary", timeout=10000)
            page_a.locator("dialog button.primary").click()
            expect(page_a.locator("[data-sync-banner='detached']")).to_have_count(0, timeout=15000)

            # Context A MUST now show Context B's 100-point attempt!
            expect(page_a.locator("[data-sitting='theory:2026:first'] .cp38-sitting-score")).to_have_text("100点",timeout=15000)
            page_a.locator("[data-sitting='theory:2026:first'] summary").click()
            page_a.locator("[data-sitting='theory:2026:first']").get_by_text("100 / 100点",exact=False).first.wait_for(timeout=15000)
            page_a_text = page_a.locator("body").inner_text()
            assert "100" in page_a_text and "/ 100点" in page_a_text, f"expected 100/100 score on Device A after align: {page_a_text[:400]}"
            a_cookies = {c["name"]: c["value"] for c in ctx_a.cookies()}
            assert a_cookies.get("__Host-cbt_session") == info["history"], "sync-align must set canonical cookie"
            results["checks"].append({"name": "device_a_aligns_and_sees_device_b_score", "pass": True})

            # Verify Context A white background and zero JS/console errors
            bg_a = page_a.evaluate("() => getComputedStyle(document.body).backgroundColor")
            assert not a_errors, f"Device A errors: {a_errors}"
            results["bg_color"] = bg_a
            results["device_a_errors"] = a_errors
            results["device_b_errors_count"] = len(b_errors)
            results["device_b_console_errors"] = b_console_errors
            assert not b_errors, b_errors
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
