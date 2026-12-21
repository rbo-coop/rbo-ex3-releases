"""Two independent browser contexts with public signaling and media, no LAN fallback."""
from online.tests.browser import go,done,joined,rider
from playwright.sync_api import sync_playwright
import time,os

def exercise(url,display,video):
    def counters():
        return time.monotonic(),display.framesVisible(),display.gapsOver25ms(),video.number,video.skipped
    args=['--mute-audio','--no-proxy-server']
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True,args=args)
        tabs=[]
        for slot,job in [(2,'2'),(3,'10')]:
            page=browser.new_page()
            tabs.append(page)
            page.on('pageerror',lambda e:print('JS',str(e).split('https')[0][:90]))
            page.add_init_script("""window.samples=[];let count=0,last=0;
            window.delays=[];
            const decoded=new WeakMap(),Native=window.VideoDecoder;
            if(Native)window.VideoDecoder=class extends Native{
              constructor(options){super({...options,output(f){decoded.set(f,performance.now());options.output(f);}})}
            };
            const draw=CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage=function(...a){
              if(this.canvas.id==='remote'){count++;delays.push(performance.now()-decoded.get(a[0]));}
              return draw.apply(this,a);
            };
            function tick(t){
              if(count!==last){samples.push([t,count]);last=count;}
              requestAnimationFrame(tick);
            }requestAnimationFrame(tick);""")
            for i in range(4):
                try:
                    resp=page.goto(url,timeout=55000)
                    print('HTTPS',resp.status,resp.headers.get('cf-ray','')[-3:])
                    if page.url.startswith(url.split("#")[0]) and ".free.pinggy.net/" in page.url and page.get_by_role("button",name="Enter site").count():
                        page.get_by_role("button",name="Enter site").click()
                        page.wait_for_timeout(1200)
                        if not page.locator('#join').count():
                            page.goto(url,timeout=15000)
                        page.wait_for_selector('#join',timeout=5000)
                        room=url.split('room=',1)[-1].split('&',1)[0].split('#',1)[0] if 'room=' in url else url.split('#',1)[-1]
                        if page.locator('#secret').is_visible():page.fill('#secret',room)
                    if resp.ok and not page.locator('#join').count():
                        print('relay prompt',page.title()[:45],page.locator('button').all_text_contents()[:3])
                    if resp.ok and page.locator('#join').count():break
                except Exception as e:print('navigation',str(e).split('https')[0][:75])
                try:page.goto('about:blank')
                except Exception:pass
                time.sleep(1)
            else:raise RuntimeError('public route unavailable')
            if os.getenv('LAN_TREE_TEST'):
                job='7' if slot==2 else '10'
            page.select_option('#job',job)
            if os.getenv('LAN_TREE_TEST'):
                page.select_option('#slot',str(slot))
                page.fill('#name','Mage' if slot==2 else 'Aco')
                page.wait_for_function("document.querySelector('#card').dataset.job==='%s-%d'"%(job,slot))
                page.click('#custom')
                page.wait_for_function("document.querySelector('#card').dataset.page==='status'")
                page.keyboard.press('ArrowUp')
                page.keyboard.press('v')
                page.wait_for_function("document.querySelector('#card').dataset.page==='moves'")
                page.keyboard.press('v')
                page.keyboard.press('z')
                page.wait_for_function("document.querySelector('#card').dataset.page==='skills'")
                for _ in range(1 if slot==2 else 5):page.keyboard.press('ArrowRight')
                page.keyboard.press('ArrowUp')
                page.keyboard.press('s')
                page.keyboard.press('z')
                page.wait_for_function("document.querySelector('#card').dataset.page==='confirm'")

            page.click('#join')
            try:page.wait_for_function("document.querySelector('#seat').textContent.endsWith('P%d')"%slot,timeout=35000)
            except Exception:
                print('join error',page.text_content('#status')[:100])
                raise
            print('Seat confirmed',page.text_content('#status'),video.number)
            page.on('console',lambda m:print('Browser',m.text[:70]) if 'Error' in m.text else None)
            print('Joined',slot)
        joined.set()
        for tab in tabs:
            tab.wait_for_function("document.querySelector('#remote')?.dataset.decoded==='yes'",timeout=30000)
            print("Decoded",tab.text_content('#seat'),video.number)
        assert go.wait(480)
        for tab in tabs:
            tab.wait_for_function("document.querySelector('#status').textContent==='Playing'",timeout=5000)
            tab.evaluate('samples.length=delays.length=0')
        start=counters()
        for tab in tabs:tab.keyboard.down('ArrowRight')
        tabs[0].wait_for_timeout(850)
        for tab in tabs:tab.keyboard.up('ArrowRight')
        # Validate movement before the chanted spells lock both casters in place.
        if os.getenv('LAN_TREE_TEST'):
            for tab in tabs:tab.keyboard.press('s')
            tabs[0].wait_for_timeout(1400)
        for i in range(37 if rider else 27):
            for tab in tabs:tab.keyboard.down('z')
            tabs[0].wait_for_timeout(60)
            for tab in tabs:tab.keyboard.up('z')
            tabs[0].wait_for_timeout(335)
        dt,visible,gaps,sent,skip=[a-b for a,b in zip(counters(),start)]
        print('Metal',round(visible/dt,2),'gaps',gaps,'encoded',round(sent/dt,2),'skip',skip)
        for i,tab in enumerate(tabs,2):
            samples=tab.evaluate('samples')
            delays=sorted(tab.evaluate('delays'))
            if delays:print('P',i,'decode to paint ms median/p95',round(delays[len(delays)//2],1),round(delays[int(.95*len(delays))],1))
            assert len(samples)>1
            span=(samples[-1][0]-samples[0][0])/1000
            diffs=sorted(b[0]-a[0] for a,b in zip(samples,samples[1:]))
            print('P',i,'draw fps',round((samples[-1][1]-samples[0][1])/span,2),'unique rAF fps',round(len(diffs)/span,2),'p95',round(diffs[int(.95*len(diffs))],1),'max',round(max(diffs),1),'gaps',sum(x>25 for x in diffs),'span',round(span,2))
        browser.close()
        done.set()
