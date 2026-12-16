function nativeBlocks(blocks,parent,goToChoices) {
  if (!Array.isArray(blocks)) return;
  for (const [i,block] of blocks.entries()) {
    const label = block.label || (block.kind === "math" ? "問題の式 " : block.kind === "svg" ? "問題図 " : "問題の表 ") + (i + 1);
    if (block.kind === "text") element("p",block.text,parent);
    else if (block.kind === "math") {
      safeMarkup(block.markup,parent,label);
      const figure=parent.lastElementChild?.querySelector(":scope > figure");
      if (figure) {
        figure.tabIndex=0;
        figure.setAttribute("role","region");
        figure.setAttribute("aria-label",label);
      }
    }
    else if (block.kind === "svg") safeMarkup(block.markup,parent,label,goToChoices);
    else if (block.kind === "table") {
      const wrap=element("div",undefined);
      wrap.className="table";
      wrap.tabIndex=0;
      wrap.setAttribute("role","region");
      wrap.setAttribute("aria-label",label);
      const table=element("table",undefined,wrap);
      const heading=element("tr",undefined,element("thead",undefined,table));
      for (const value of block.headers) element("th",value,heading).scope="col";
      const body=element("tbody",undefined,table);
      for (const row of block.rows) {
        const line=element("tr",undefined,body);
        for (const value of row) element("td",value,line);
      }
      wrapMedia(wrap,parent,label);
    }
  }
}
