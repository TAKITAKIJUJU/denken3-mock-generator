root => {
  const q = s => document.querySelector(s);
  const pane = q('.workspace-scroll');
  const box = e => e.getBoundingClientRect();
  const body = box(pane), footer = box(q('.cbt-footer'));
  const labels = [...root.querySelectorAll('label.choice')];
  const radios = [...root.querySelectorAll('input[type=radio]')];
  const size = e => Math.min(box(e).height,box(e).width);
  const flat = 'dialog[open],.review-details,[data-correct],.review-summary,img,iframe,object,embed,a[href*=".pdf"]';
  const svg = [...root.querySelectorAll('figure svg text')].map(t => {
    const sy=t.getScreenCTM(),f=parseFloat(getComputedStyle(t).fontSize);
    return Math.round(f*Math.hypot(sy.c,sy.d)*10)/10;
  });
  // Pace extends diagrams into the white reading margin. Check actual rendered
  // containment through every clipping ancestor, not the text-column width.
  const diagrams=[...root.querySelectorAll('.media-frame > figure > svg')];
  const fits = svg => {
    const b=box(svg);
    if (b.left<-0.5||b.right>innerWidth+0.5||b.width<=0||b.height<=0) return false;
    for(let a=svg.parentElement;a;a=a.parentElement){
      const r=box(a);
      if(getComputedStyle(a).overflowX!=='visible'&&(b.left<r.left-.6||b.right>r.right+.6))return false;
    }
    return true;
  };
  const insideBleed = e=>getComputedStyle(e).overflowX==='visible' &&
    e.matches('.media-frame,fieldset') && diagrams.some(node=>e.contains(node) && fits(node) &&
      Math.abs(box(e).left+e.scrollWidth-box(node).right)<=1.5);
  const clip = [...root.querySelectorAll('p,h2,h3,h4,legend,.choice-body,.choice-text,fieldset,figure,.media-frame,table')].filter(
    e=>!insideBleed(e)&&e.clientWidth>0&&e.scrollWidth>e.clientWidth+1&&['hidden','clip','visible'].includes(getComputedStyle(e).overflowX)&&!e.closest('.table,figure[tabindex]'));
  const hit = labels.every(l => {
    l.scrollIntoView({block:'center',behavior:'instant'});
    const b=box(l),x=b.left+b.width/2,y=Math.max(b.top,body.top)+(Math.min(b.bottom,body.bottom)-Math.max(b.top,body.top))/2;
    const target=document.elementFromPoint(x,y);
    return target && (target===l || l.contains(target)) && b.left>=-1 && b.right<=innerWidth+1;
  });
  const bad = [];
  if(!hit)bad.push('choice-hit');
  if(!labels.length || labels.length!==radios.length || radios.some(r=>!(r.getAttribute('aria-label')||r.closest('label').textContent.trim())))bad.push('choice-label');
  if(q('dialog[open]') || root.querySelector(flat))bad.push('overlay-or-reveal-or-fallback');
  if(pane.scrollWidth>pane.clientWidth+1 || document.documentElement.scrollWidth>innerWidth+1)bad.push('overflow');
  if(footer.top<body.bottom-.5 || footer.bottom>innerHeight+1 || body.height<1 || q('#study-nav')?.getBoundingClientRect().width)bad.push('workspace-occluded');
  if(!diagrams.every(fits))bad.push('svg-containment');
  if(clip.length)bad.push('clip');
  if(svg.some(k=>!(k>0)))bad.push('svg-hidden');
  return {bad,visibleChoices:labels.length,svgMin:svg.length?Math.min(...svg):null,
    availableHeight:Math.floor(body.height),minTap:Math.min(...labels.map(size)),
    choiceGraphics:root.querySelectorAll('label.choice svg:not(.z-icon):not([aria-hidden=true])').length,
    choiceLong:[...root.querySelectorAll('.choice-text')].filter(n=>n.innerText.trim().length>40).length,
    labelSample:svg.length};
}
