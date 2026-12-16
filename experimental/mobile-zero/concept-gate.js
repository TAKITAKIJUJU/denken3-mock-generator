"use strict";
(async () => {
  const label = document.querySelector("#z-gate");
  const key = "d3.zero-design.link";
  let proof = window.location.hash.match(/^#design=([a-f0-9]{64})$/)?.[1] ?? "";
  if (proof) {
    window.history.replaceState(null, "", window.location.pathname);
    try { sessionStorage.setItem(key, proof); } catch {}
  } else try { proof = sessionStorage.getItem(key) || sessionStorage.getItem("d3.past-cbt.link") || ""; } catch {}
  if (!/^[a-f0-9]{64}$/.test(proof)) { label.textContent = "案内された比較用リンクから開いてください。"; return; }
  try {
    const reply = await fetch("/test/design-data", {
      credentials: "omit", cache: "no-store", redirect: "error", mode: "same-origin",
      headers: {"X-Native-Preview": proof},
    });
    if (!reply.ok) throw new Error("Preview denied");
    const resource = await reply.json();
    const doc = new DOMParser().parseFromString(resource.html, "text/html");
    if (doc.querySelector("script, iframe, object, embed, link")) throw new Error("Unexpected document");
    const style = document.createElement("style"); style.textContent = resource.css;
    document.head.append(style);
    document.body.replaceChildren(...doc.body.childNodes);
    const script = document.createElement("script"); script.textContent = resource.code;
    document.body.append(script);
  } catch { label.textContent = "比較画面を開けませんでした。案内されたリンクを開き直してください。"; }
})();
