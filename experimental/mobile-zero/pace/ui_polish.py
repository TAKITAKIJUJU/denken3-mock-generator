"""Compile the Pace-only mobile surface from the isolated, pinned HTML shells."""
import base64
import hashlib
from pathlib import Path
import re


def exact(s, old, new):
    if s.count(old) != 1:
        raise ValueError('Expected one Pace UI anchor: ' + old[:45])
    return s.replace(old, new, 1)


def polish(page: str) -> str:
    sheet = Path(__file__).with_name('pace.css').read_text(encoding='utf-8')
    styles = re.findall(r'<style>.*?</style>', page, re.S)
    if len(styles) != 1 or '</style' in sheet.lower():
        raise ValueError('Unexpected sheet count or shape')
    page = exact(page, styles[0], '<style>' + sheet + '</style>')
    # Synthetic shells still have the old MathML-only zoom description.
    old_label = 'const name = "選択肢 " + radio.value + " の式";'
    if old_label in page:
        page = exact(page, old_label, 'const name = "選択肢 " + radio.value + (formula.querySelector("svg") ? " の図" : " の式");')

    page = exact(page, 'element("p",courseFacts(course),detail).className="course-facts";', '''const facts = courseFacts(course).split(" · ");
      if (facts.length === 4) {
        const specs = element("div", undefined, detail);
        specs.className = "z-exam-facts";
        for (const item of [facts[0],facts[2],facts[3]]) {
          const box = element("span", undefined, specs);
          const digits = item.match(/^\\d+/)?.[0] || "";
          element("strong",digits,box);
          box.append(item.slice(digits.length));
        }
        element("p",facts[1],detail).className = "z-exam-slots";
      } else element("p",courseFacts(course),detail).className="course-facts";''')

    page = exact(page, 'const svg = node.querySelector("svg");', '''const svg = node.querySelector("svg");
    // Read rendered text geometry before reparenting. Do not edit SVG attributes.
    let smallest = Infinity;
    if (svg) for (const label of svg.querySelectorAll("text,tspan")) {
      const ctm = label.getScreenCTM();
      const size = parseFloat(getComputedStyle(label).fontSize);
      const px = ctm && size * Math.hypot(ctm.c,ctm.d);
      if (px > 0 && label.getClientRects().length) smallest = Math.min(smallest,px);
    }
    const readingScale = Math.min(3, Math.max(1.25, 17 / smallest));''')
    page = exact(page, 'Math.max(1.25, Math.min(displayRatio, 2))','Math.max(readingScale, Math.min(displayRatio, 2))')
    page = exact(page, '''  zoom.setAttribute("aria-haspopup", "dialog");
}''', '''  zoom.setAttribute("aria-haspopup", "dialog");
  zoom.prepend(examIcon("zoom"));
  // Only standalone diagrams. Inside an answer, tapping the label must select it.
  if (content.querySelector("svg")) {
    content.addEventListener("click", event => {
      if (!modal && frame.contains(content) && !event.defaultPrevented) zoom.click();
    });
  }
}''')
    page = exact(page, 'const resize = new ResizeObserver(() => {', '''function showExtent() {
      const width = Math.max(1, pan.scrollWidth);
      const fraction = pan.clientWidth / width;
      tools.style.setProperty("--pan-width", fraction < .998 ? String(fraction) : "0");
      tools.style.setProperty("--pan-x", (100 * pan.scrollLeft / width) + "%");
    }
    pan.addEventListener("scroll", showExtent, {passive:true});
    const resize = new ResizeObserver(() => {
      showExtent();''')
    page = exact(page, 'resize.observe(pan);', 'resize.observe(pan);\n    resize.observe(canvas);')
    # Preserve existing policy; change only the digest of the single inline script.
    scripts = re.findall(r'<script>(.*?)</script>', page, re.S)
    if len(scripts) != 1:
        raise ValueError('Expected one inline script')
    sha = base64.b64encode(hashlib.sha256(scripts[0].encode('utf-8')).digest()).decode('ascii')
    page, count = re.subn(r'(?<=sha256-)[A-Za-z0-9+/=]{44}', sha, page)
    if count != 1:
        raise ValueError('Unexpected inline script hash count')
    return page
