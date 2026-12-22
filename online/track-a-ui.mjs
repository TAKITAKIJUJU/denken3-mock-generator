// Inert shell and same-origin assets. Private text is fetched after authentication;
// none is templated into markup, links, browser history, local storage, or logs.
export function trackAHTML() { return `<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light only">
<meta name="referrer" content="no-referrer"><title>計算解説の資料室 | 電験三種</title>
<link rel="stylesheet" href="/track-a.css"><script defer src="/track-a.js"></script></head><body>
<header><div><a href="/">教材一覧に戻る</a><span>本人用</span></div></header>
<main><p class="kicker">計算演習の参考資料</p><h1>計算解説の資料室</h1>
<p class="intro">各例題の数値・条件に限った解説です。模試の問題と見た目が似ていても、条件が違えば答えは変わります。</p>
<p id="status" role="status" aria-live="polite">読み込み中です。</p>
<section id="library" aria-label="例題の一覧" hidden>
<label for="subject">科目</label><select id="subject"><option value="">すべての科目</option><option value="theory">理論</option><option value="power">電力</option></select>
<label for="query">例題を探す</label><input id="query" type="search" placeholder="問題文の冒頭の言葉で検索" autocomplete="off">
<p id="matches" aria-live="polite"></p><ul id="shelf"></ul></section>
<article id="detail" hidden><button id="back" type="button">例題の一覧に戻る</button>
<h2 id="item-title" tabindex="-1"></h2><p id="flags" class="notice"></p>
<h3>問題と選択肢</h3><p id="stem" class="prose"></p><ol id="choices"></ol>
<div id="tabstrip" role="tablist" aria-label="解説の読み方">
<button type="button" id="tab-a" role="tab" aria-controls="panel-a" aria-selected="true">理解重視</button>
<button type="button" id="tab-b" role="tab" aria-controls="panel-b" aria-selected="false" tabindex="-1">実戦攻略</button>
</div><section id="panel-a" class="panel" role="tabpanel" aria-labelledby="tab-a" tabindex="0"></section>
<section id="panel-b" class="panel" role="tabpanel" aria-labelledby="tab-b" tabindex="0" hidden></section></article>
<noscript>資料室の表示には JavaScript が必要です。</noscript></main></body></html>`; }

export function trackAStyle() { return `
:root{color-scheme:only light;background:white;color:#16263a;font:100%/1.7 system-ui,"Noto Sans JP",sans-serif}
*{box-sizing:border-box}body{margin:0;background:#fff}header{background:#173653;color:white}
header div,main{max-width:49rem;margin:auto;padding:0 1rem}header div{display:flex;justify-content:space-between;align-items:center}
header a{display:inline-flex;align-items:center;color:#fff;min-height:48px}main{padding-block:1.25rem 3rem}
h1,h2,h3,p{margin:0 0 .65rem}h1,h2{line-height:1.35}h1{font-size:1.65rem}h2{font-size:1.3rem}h3{font-size:1.05rem}
.kicker{color:#28577a;font-size:.85rem;font-weight:700}.intro,.notice{border-left:3px solid #386889;padding:.25rem .7rem}
#status,#matches{color:#384c5c;margin:.8rem 0}label{display:block;font-weight:700}
button,select,input{font:inherit;color:#182c42;border:1px solid #8092a3;border-radius:.45rem;background:white;min-height:46px;max-width:100%}
input,select{display:block;width:100%;padding:.4rem .7rem;margin:.25rem 0 .7rem}
button{padding:.35rem .8rem;cursor:pointer}button:focus-visible,a:focus-visible,select:focus-visible,input:focus-visible,[tabindex]:focus-visible{outline:3px solid #14699e;outline-offset:2px}
#shelf,ol,ul{padding-inline-start:1.65rem}#shelf{list-style:none;padding:0}#shelf li+li{margin-top:.45rem}
#shelf button{display:block;text-align:left;width:100%;padding:.55rem .75rem}.prefix{display:block;color:#355a75;font-size:.82rem;font-weight:700}
#back{margin:0 0 1rem}#detail h3{margin-top:1rem}#tabstrip{display:flex;gap:.4rem;margin-top:1.5rem}#tabstrip button{flex:1}
[aria-selected=true]{background:#173653;color:white;border-color:#173653}.panel{border-top:2px solid #173653;margin-top:.55rem}
.prose,li,.panel p,button,.notice{white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}.panel li+li{margin-top:.4rem}
.reason{border-top:1px solid #ced7df;padding:.4rem 0}.reason b{display:block}
[hidden]{display:none!important}`; }

// Serialized as a static same-origin script; every visible source value is a text node.
function runShelf() {
  'use strict';
  const $ = id => document.getElementById(id), put=(id,v)=>{$(id).textContent=v;};
  const make=(tag,v)=>{const e=document.createElement(tag);if(v!==undefined)e.textContent=v;return e;};
  const subjectNames={theory:'理論',power:'電力'};
  let rows=[], current=null, opener=null, seq=0, catalogMessage='';
  const result = (status,message) => {put('status',message);$('status').setAttribute('role',status==='error'?'alert':'status');};
  function wipeDetail(){current=null;for(const id of ['stem','choices','flags','item-title','panel-a','panel-b'])$(id).replaceChildren();$('detail').hidden=true;}
  function wipe(){++seq;wipeDetail();rows=[];opener=null;catalogMessage='';$('library').hidden=true;$('shelf').replaceChildren();put('matches','');$('query').value='';$('subject').value='';}
  function tab(i,focus=false){['a','b'].forEach((s,n)=>{const b=$('tab-'+s);b.setAttribute('aria-selected',String(i===n));b.tabIndex=i===n?0:-1;$('panel-'+s).hidden=i!==n;if(i===n&&focus)b.focus();});}
  function drawList(){
    const sub=$('subject').value, q=$('query').value.trim().normalize('NFKC').toLowerCase(), ul=$('shelf');
    const matches=rows.filter(r=>(!sub||r.subject===sub)&&(!q||(r.title||'').normalize('NFKC').toLowerCase().includes(q)));
    ul.replaceChildren();put('matches',matches.length?'表示中：'+matches.length+'件':'該当する例題はありません。');
    for(const r of matches){const b=make('button'),li=make('li'),label=make('span',r.label);
      b.type='button';label.className='prefix';b.append(label,document.createTextNode(r.title||'例題を開く'));
      b.addEventListener('click',()=>{opener=b;void loadItem(r);});li.append(b);ul.append(li);}
  }
  async function get(path){
    const res=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'}});
    if(!res.ok)throw Object.assign(new Error(),{status:res.status});return res.json();
  }
  function error(e){
    wipe();result('error',(e?.status===401||e?.status===403)?'本人ログインを確認できません。教材一覧からログインし直してください。':'資料を確認できませんでした。教材一覧から開き直してください。');
  }
  async function start(){
    wipe();const ticket=seq;
    try{const data=await get('/api/track-a');if(seq!==ticket)return;
      const counts={theory:0,power:0};
      rows=data.entries.filter(r=>r.available===true&&Object.hasOwn(subjectNames,r.subject)).map(r=>({...r,label:subjectNames[r.subject]+'・例題 '+(++counts[r.subject])}));
      if(rows.length!==data.enabledCount||data.entries.length!==data.count)throw new Error();
      catalogMessage='全'+data.count+'件のうち閲覧可能 '+rows.length+'件（理論 '+counts.theory+'件、電力 '+counts.power+'件）。除外 '+(data.count-rows.length)+'件は表示しません。';
      result('ok',catalogMessage);drawList();$('library').hidden=false;
    }catch(e){if(seq===ticket)error(e);}
  }
  function section(root,title,content,type='p'){
    root.append(make('h3',title));
    if(type==='p'){root.append(make('p',content));return;}
    const l=make(type);for(const line of content)l.append(make('li',line));root.append(l);
  }
  function render(r){
    const s=r.source,a=r.explanation.tab_a_beginner,b=r.explanation.tab_b_exam;
    const subject=subjectNames[r.subject], row=rows.find(v=>v.id===r.id&&v.subject===r.subject);
    if(!row||!subject||!Array.isArray(s.choices)||s.choices.length!==5||!Number.isInteger(s.answer_index)||s.answer_index<0||s.answer_index>=5||!Array.isArray(b.choice_explanations)||b.choice_explanations.length!==5)throw new Error();
    const why=b.choice_explanations.slice().sort((x,y)=>x.index-y.index);
    if(!why.every((v,i)=>v.index===i&&v.is_correct===(i===s.answer_index)))throw new Error();
    wipeDetail();put('item-title',row.label);
    const gate=r.audit.gate==='PASSED'?'厳格検証：通過。':r.audit.gate==='HUMAN_REVIEW_ONLY'?'厳格検証：人による確認が必要です。':null;
    if(!gate||r.audit.source_approved!==false)throw new Error();
    put('flags',gate+(r.audit.legacy_status==='HOLD'?' 旧版HOLDは解除していません。':'')+' 参考閲覧用。教材としての正式採用ではありません。');
    put('stem',s.stem);s.choices.forEach(v=>$('choices').append(make('li',v)));
    const beginner=$('panel-a'),exam=$('panel-b');
    section(beginner,'なぜこの考え方を使うか',a.why_this_rule);
    section(beginner,'途中式をたどる',a.steps,'ol');
    section(beginner,'単位と符号で迷いやすい点',a.unit_and_sign_pitfalls,'ul');
    if(r.explanation.related_formulas?.length)section(beginner,'関連する式',r.explanation.related_formulas,'ul');
    section(exam,'最初に見るところ',b.first_look);
    section(exam,'本番の最短手順',b.fast_steps,'ol');
    section(exam,'検算',b.verification);
    exam.append(make('h3','五つの選択肢の判定理由'));
    why.forEach((v,i)=>{const block=make('div');block.className='reason';
      block.append(make('b','選択肢 '+(i+1)+'（'+(v.is_correct?'正答':'誤答')+'） '+s.choices[i]),make('p',v.reason));
      if(v.correction)block.append(make('p','確認：'+v.correction));exam.append(block);});
    current=row.id;tab(0);$('detail').hidden=false;$('item-title').focus();
  }
  async function loadItem(r){
    const ticket=++seq;$('library').hidden=true;wipeDetail();result('ok','読み込み中です。');
    try{const data=await get('/api/track-a?id='+encodeURIComponent(r.id));if(seq!==ticket)return;
      if(data.entry?.id!==r.id)throw new Error();render(data.entry);
      result('ok','');history.pushState({trackAItem:true},'',location.href);window.scrollTo(0,0);
    }catch(e){if(ticket===seq)error(e);}
  }
  const back=()=>{++seq;wipeDetail();if(rows.length){$('library').hidden=false;result('ok',catalogMessage);opener?.focus();}};
  $('back').addEventListener('click',()=>history.state?.trackAItem?history.back():back());
  window.addEventListener('popstate',()=>{back();});
  $('subject').addEventListener('change',drawList);$('query').addEventListener('input',drawList);
  ['a','b'].forEach((s,i)=>{$('tab-'+s).addEventListener('click',()=>tab(i));$('tab-'+s).addEventListener('keydown',e=>{
    if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();tab(e.key==='Home'?0:e.key==='End'?1:1-i,true);}
  });});
  window.addEventListener('pagehide',()=>{wipe();result('ok','');});
  window.addEventListener('pageshow',e=>{if(e.persisted)void start();});
  void start();
}
export function trackAScript(){return '('+runShelf.toString()+')();';}
