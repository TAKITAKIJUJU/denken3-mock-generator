async () => {
  await document.fonts.ready;
  const errors = [];
  for (const svg of document.querySelectorAll("svg")) {
    if (!svg.getScreenCTM() || !svg.viewBox.baseVal.width) {
      errors.push("missing SVG viewport");
      continue;
    }
    const section = svg.closest("section");
    const title = section?.querySelector("h2")?.textContent ?? "fixture";
    const bounds = svg.viewBox.baseVal;
    const inv = svg.getScreenCTM().inverse();
    const render = (node, x, y) => new DOMPoint(x, y).matrixTransform(node.getScreenCTM()).matrixTransform(inv);
    const labels = [...svg.querySelectorAll("text")].map(node => {
      const box = node.getBBox();
      const a = render(node, box.x, box.y), b = render(node, box.x + box.width, box.y + box.height);
      if (!node.textContent.trim()) errors.push(title + " empty text");
      return {x:a.x, y:a.y, right:b.x, bottom:b.y, text:node.textContent};
    });
    for (const [index, label] of labels.entries()) {
      if (labels.slice(index + 1).some(other =>
          Math.min(label.right, other.right) - Math.max(label.x, other.x) > 2 &&
          Math.min(label.bottom, other.bottom) - Math.max(label.y, other.y) > 2))
        errors.push(title + " overlapped labels: " + label.text);
    }
    for (const node of svg.querySelectorAll("polyline, line, path, circle, rect, text")) {
      if (node.closest("defs") || !node.getScreenCTM()) continue;
      const box = node.getBBox();
      const matrix = node.getScreenCTM();
      const local = inv.multiply(matrix);
      const style = getComputedStyle(node);
      const pen = style.stroke === "none" ? 0 : parseFloat(style.strokeWidth)/2;
      const penX = Math.hypot(local.a, local.c)*pen;
      const penY = Math.hypot(local.b, local.d)*pen;
      const corners = [render(node, box.x, box.y), render(node, box.x + box.width, box.y),
                       render(node, box.x, box.y + box.height), render(node, box.x + box.width, box.y + box.height)];
      if (corners.some(p => p.x-penX < bounds.x-.2 || p.y-penY < bounds.y-.2 ||
            p.x+penX > bounds.x+bounds.width+.2 || p.y+penY > bounds.y+bounds.height+.2))
        errors.push(title + " clip");
      if (!pen || !["polyline", "line", "path"].includes(node.localName)) continue;
      const length = node.getTotalLength();
      const steps = Math.ceil(length * Math.max(1, Math.hypot(local.a, local.b), Math.hypot(local.c, local.d))*2);
      let collision;
      for (let i=0; i<=steps && !collision; i++) {
        const q = node.getPointAtLength(length*i/Math.max(1, steps));
        const p = render(node, q.x, q.y);
        // Ignore contact with font-box padding, while checking all of its
        // interior, rather than a center point. Terminals and symbols may touch.
        collision = labels.find(b => p.x+penX > b.x+1.5 && p.x-penX < b.right-1.5 &&
                                    p.y+penY > b.y+2 && p.y-penY < b.bottom-2);
      }
      if (collision) errors.push(title + " text crosses stroke: " + collision.text);
    }
  }
  return errors;
}
