// Conservative DOM contrast sampler for solid, opaque text; gradients/opacity/overlays are out of scope.
()=> {
 const parse=s=>s.match(/[0-9.]+/g)?.map(Number)||[], lum=s=>parse(s).slice(0,3).map(n=>{n/=255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4}).reduce((t,x,i)=>t+x*[.2126,.7152,.0722][i],0),
 ratio=(a,b)=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05),
 opaque=c=>[1,undefined].includes(parse(c)[3]),
 under=e=>{for(;e;e=e.parentElement){let s=getComputedStyle(e);if(s.backgroundImage!=='none'||s.opacity!=1)return null;if(opaque(s.backgroundColor))return s.backgroundColor;if(parse(s.backgroundColor)[3])return null}return 'rgb(255,255,255)'},
 visible=e=>e.checkVisibility({checkVisibilityCSS:true,checkOpacity:true})&&e.getClientRects().length&&(!document.querySelector('dialog[open]')||e.closest('dialog'))&&!e.closest('option,details:not([open]) > :not(summary),button:disabled,select:disabled,.choice.disabled');
 let seen=0,ignored=0,missing=[],txtMin=Infinity,edges={},fg={},ratios={},controlBoxes={},problem=[];
 for(const el of document.querySelectorAll('body *')) {
  if(!visible(el))continue;
  const s=getComputedStyle(el),bg=under(el),key=el.tagName+'.'+el.className;
  if(Array.from(el.childNodes).some(n=>n.nodeType===3&&n.nodeValue.trim())){
   if(!bg||!opaque(s.color))ignored++;else{
    let r=ratio(bg,s.color),threshold=parseFloat(s.fontSize)>=(Number(s.fontWeight)>=700?18.667:24)?3:4.5;
    seen++;txtMin=Math.min(txtMin,r);
    if(r<threshold)problem.push([key,r.toFixed(3),threshold]);
    fg[s.color+' / '+bg]=+r.toFixed(3)
   }
  }
  if(!el.matches('label.choice,button,a[href],summary,select'))continue;
  let outside=under(el.parentElement);
  if(!bg||!outside)continue;
  let type=el.matches('label.choice')?(el.matches(':has(:checked)')?'checked':'unchecked'):el.matches('button.primary')?'primary':el.matches('a[href]')?'link':el.tagName;
  if(parseFloat(s.borderTopWidth)>0&&opaque(s.borderTopColor)&&s.borderTopStyle!='none'){
   let r=ratio(s.borderTopColor,outside);edges[type+' '+s.borderTopColor+' / '+outside]=+r.toFixed(3);
  }
  if(s.outlineStyle!=='none'&&opaque(s.outlineColor)){
   let r=ratio(s.outlineColor, outside);edges[type+' focus '+s.outlineColor+' / '+outside]=+r.toFixed(3)
  }
 }
 return {seen,ignored,textMin:+txtMin.toFixed(3),problem,fg,edges}
}
