"""Offline Chromium acceptance on the actual private HTML and manifest."""
import shutil,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from .r5_cbt import load

def check_tabs(details,enabled,version):
    tabs=details.get_by_role('tab')
    if not enabled:
        assert not details.locator('[role=tablist]').count()
        return
    assert tabs.count()==2
    summary=details.locator('.review-summary')
    before=summary.inner_text()
    for i in (0,1,0):
        tab=tabs.nth(i)
        if i or tab.get_attribute('aria-selected')!='true':tab.click()
        assert tab.get_attribute('aria-selected')=='true'
        assert tab.evaluate('t=>t.clientHeight>=44 && t.scrollWidth<=t.clientWidth+1')
        panel=details.locator('#'+tab.get_attribute('aria-controls'))
        expect(panel).to_be_visible()
        assert panel.get_attribute('aria-labelledby')==tab.get_attribute('id')
        if version=='R5g':
            assert panel.locator(':scope > h3').count()==(4 if i or not details.locator('math').count() else 3)
            assert panel.locator(':scope > ol > li').count()>=(2 if i else 1)
        assert summary.inner_text()==before and summary.is_visible()
        if i==0 and details.locator("math").count():expect(panel.locator("math")).to_be_visible()
        assert panel.evaluate("""p=>p.scrollWidth<=p.clientWidth+1 &&
            document.documentElement.scrollWidth<=innerWidth+1 &&
            [...p.querySelectorAll('figure')].every(f=>f.scrollWidth<=f.clientWidth+1 || getComputedStyle(f).overflowX==='auto')""")

def run(browser,html,c,route,miss):
    ctx=browser.new_context(viewport=dict(width=360,height=800),is_mobile=True,has_touch=True,offline=True)
    try:
        page=ctx.new_page()
        page.set_default_timeout(3200)
        errors=[]
        page.on('pageerror',lambda e:errors.append(type(e).__name__))
        page.add_init_script("if (!localStorage.length) localStorage.setItem('denken3.personal.synthetic','sentinel')")
        url='https://r5b.invalid/'
        ctx.route(url,lambda r:r.fulfill(body=Path(html).read_bytes(),content_type='text/html;charset=utf-8'))
        page.goto(url)
        button=lambda name:page.get_by_role('button',name=name,exact=True)
        def click(name):button(name).click()
        source=Path(html).read_text()
        version='R5g' if 'isolated.r5g.' in source else 'R5f'
        pilot='isolated.'+version.lower()+'.' in source
        click((c.label.replace('R5e',version) if pilot else c.label)+' 開始')
        click('開始する')
        value=0
        for n,row in enumerate(c.questions,1):
            expect(page.locator('#question-heading')).to_have_text(f'問{n}')
            if n in (17,18) and route:
                if n==route:click('このB問題を選ぶ')
                else:assert page.locator('fieldset input:enabled').count()==0
            assert not page.locator('.review-details,[data-correct]').count()
            assert '正答 ' not in page.locator('article').inner_text()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            assert page.evaluate("""()=> !document.querySelector('article table.conditions') &&
                getComputedStyle(document.querySelector('.choice input')).clipPath!=='none' &&
                [...document.querySelectorAll('article,article p,article svg,.choice-body')].every(e=>e.scrollWidth<=e.clientWidth+1)""")
            if len(row['parts'])==1:
                assert page.locator('article fieldset.single').count()==1
                expect(page.locator('article>p').first).to_have_text(row['stem']+row['parts'][0]['prompt'])
            if row['figure']:
                assert button('問題図を拡大').count()==1
                if n in (7,18):
                    click('問題図を拡大')
                    expect(page.locator('dialog svg').first).to_be_visible()
                    page.locator('dialog').get_by_role('button',name='拡大',exact=True).click()
                    page.keyboard.press('Escape')
                    expect(page.locator('article .media-frame svg')).to_have_count(1)
                assert not page.locator('article table.conditions').count()
                assert page.locator('article .media-frame svg').count()==int('<svg' in row['figure'])
                assert page.evaluate('''()=>[...document.querySelectorAll('.conditions, article .media-frame svg')].every(e=>{
                    const r=e.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth+1 && r.height>0})''')
            assert page.locator('#pace').count()==1
            for i,q in enumerate(row['parts']):
                el=page.locator('fieldset').nth(i)
                if q['formula']:
                    assert el.locator('math').count()==5
                    assert el.locator('math').evaluate_all("""ms=>ms.every(m=>m instanceof MathMLElement && m.getBoundingClientRect().width>0)""")
                if route and n>=17 and n!=route:continue
                answer=q['correct']
                if miss and n==1:answer=answer%5+1
                else:value+=q['points']
                assert q['lines'][0] not in el.inner_text()
                radio=el.locator(f'input[value="{answer}"]')
                radio.evaluate('(r)=>r.click()')
                expect(radio).to_be_checked()
                if n==1:
                    assert button('回答を消す').first.evaluate('''b=>{
                      b.scrollIntoView({block:'center',behavior:'instant'});
                      return b.getBoundingClientRect().bottom<=document.querySelector('.cbt-footer').getBoundingClientRect().top+1}''')
                if n==1 or n==route and i==0:
                    page.reload()
                    expect(radio).to_be_checked()
                    assert page.evaluate("""()=>Object.keys(localStorage).filter(x=>/^isolated[.]r5[efg][.]/.test(x)).length===1 &&
                        !Object.values(localStorage).some(x=>/"(correct|lines|rationales|packed)":/.test(x))""")
            if n<len(c.questions):button('次へ').evaluate('(b)=>b.click()')
        assert page.locator('#pace').evaluate('b=>b.max===20 && b.position===1')
        click('問題一覧')
        page.get_by_role('dialog',name='問題一覧').get_by_role('button',name='終了確認へ').click()
        click('提出して採点')
        assert value==(95 if miss else 100)
        expect(page.locator('.result-score')).to_have_text(f'{value} / 100点')
        page.reload()
        expect(page.locator('.result-score')).to_have_text(f'{value} / 100点')
        click('問題別に復習')
        click('復習一覧')
        page.locator('.jump-grid button').first.click()
        for n,row in enumerate(c.questions,1):
            if route and n>=17 and n!=route:continue
            expect(page.locator('#question-heading')).to_have_text(f'問{n}')
            for i,q in enumerate(row['parts']):
                details=page.locator('.review-details').nth(i)
                check_tabs(details,pilot and c.label.endswith('電力 年度別A 第1回'),version)
                expect(details).to_contain_text(q['lines'][0])
                if q['formula']:assert details.locator('math').count()==1
            if n<(route or len(c.questions)) and not (n==16 and route==18):
                button('次へ').evaluate('(b)=>b.click()')
            elif n==16 and route==18:
                click('復習一覧')
                page.locator('.jump-grid').get_by_role('button',name='問18',exact=False).click()
        assert not errors
        assert page.evaluate("""()=>localStorage.getItem('denken3.personal.synthetic')==='sentinel' &&
            Object.keys(localStorage).length===3 && Object.keys(localStorage).filter(x=>x.startsWith('denken3.')).length===1""")
    finally:ctx.close()

def main(src,html):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        for j,c in enumerate(load(src)):
            for r in ([17,18] if c.optional else [None]):
                print(j+1,r,flush=True)
                run(browser,html,c,r,False)
            if j==0:run(browser,html,c,None,True)
        browser.close()
    print('PASS 12 courses, 18 routes, negative score')
if __name__=='__main__':main(*sys.argv[1:])
