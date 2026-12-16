scope => {
  // Actual papers can contain an intentional, non-printing MathML function-application token.
  // Only omit U+2061 mo from *painted glyph* comparisons; nothing is removed from the document.
  const apply = n => n.localName === "mo" && n.textContent === "\u2061";
  const rect = e => e.getBoundingClientRect(), errors = new Set();
  const check = (pass, name) => { if (!pass) errors.add(name); };
  function row(element, name) {
    const children = [...element.children].filter(e => e.localName !== "mspace" && !apply(e));
    if (getComputedStyle(element).direction === "rtl") children.reverse();
    for (let i = 1; i < children.length; i++) {
      const a = rect(children[i - 1]), b = rect(children[i]);
      const overlap = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      // Adjacent glyphs can overhang slightly. Compare line bands, not exact y.
      check(b.left >= a.right - 2 && overlap > .12 * Math.min(a.height, b.height), name);
    }
  }
  for (const m of scope.querySelectorAll("math")) {
    const kind = m.closest("[data-probe]")?.dataset.probe || "root";
    check(getComputedStyle(m).display.split(/\s+/).includes("math"), "display");
    check(m.childElementCount > 0, "empty");
    for (const n of [m, ...m.querySelectorAll("*")]) {
      check(n.namespaceURI === "http://www.w3.org/1998/Math/MathML", "namespace");
      const expected = {mfrac:2, msub:2, msup:2, msubsup:3}[n.localName];
      if (expected) check(n.childElementCount === expected, "arity");
      if (!apply(n) && /^(mi|mn|mo|mtext)$/.test(n.localName)) {
        const b = rect(n);
        check(b.height > 0 && b.width > 0 && n.checkVisibility({checkVisibilityCSS:true,checkOpacity:true}), kind);
        check(b.top >= rect(m).top - 2 && b.bottom <= rect(m).bottom + 2, "clip");
      }
      if (["math","mrow","msqrt"].includes(n.localName)) row(n, kind);
    }
    for (const f of m.querySelectorAll("mfrac")) {
      const [a,b] = [...f.children].map(rect);
      check(a.bottom <= b.top + 1 && Math.abs(a.left + a.width / 2 - b.left - b.width / 2) <= 2, "fraction");
    }
    for (const s of m.querySelectorAll("msqrt")) {
      const b = rect(s);
      check(s.childElementCount > 0 && [...s.children].every(c => rect(c).left >= b.left - 1 &&
        rect(c).right <= b.right + 1 && rect(c).top >= b.top - 1 && rect(c).bottom <= b.bottom + 1), "radical");
    }
    for (const s of m.querySelectorAll("msub,msup,msubsup")) {
      const [base,index,upper] = [...s.children].map(rect);
      const mid = r => (r.top + r.bottom) / 2;
      check(index.left >= base.right - 2 && (s.localName === "msup" ? mid(index) < mid(base) :
        mid(index) > mid(base)) && (!upper || (upper.left >= base.right - 2 && mid(upper) < mid(base))), "scripts");
    }
    const cell = m.closest("td");
    if (cell) {
      const c = rect(cell), b = rect(m);
      check(c.left <= b.left + 1 && c.right >= b.right - 1 && c.top <= b.top + 1 && c.bottom >= b.bottom - 1, "cell");
      if (cell.nextElementSibling) check(c.right <= rect(cell.nextElementSibling).left + 1, "cell");
    }
    const matrix = m.querySelector("mtable");
    if (matrix) {
      const [a,b,c,d] = [...matrix.querySelectorAll("mtd")].map(rect);
      check(a.right <= b.left + 1 && c.right <= d.left + 1 && a.bottom <= c.top + 1, "matrix");
    }
  }
  return [...errors];
}