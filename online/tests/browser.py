import os
rider=os.getenv("LAN_RIDER")=="1"
import threading,time
from playwright.sync_api import sync_playwright
done=threading.Event()
go=threading.Event()
coords=[]
third=[]
joined=threading.Event()
pause=threading.Event()
moves=set()
def check(n,read):
    if n<0:
        print('P2 range',min(coords),max(coords),'states',moves)
        if rider:return
        assert max(coords)-min(coords)>30 and 1 in moves
        assert max(third)-min(third)>30,third[:4]
        print('PASS Chrome WebRTC to EX3 P2 and P3')
    elif n>=(5 if rider else 310):
        _,who,p3=read(0xadff5c,3)
        assert who and p3
        third.append(read(p3+152)[0])
        coords.append(read(who+152)[0])
        moves.add(read(who+96)[0]&255)
        go.set()
def exercise(url,display,video):
    def counters():
        return (time.monotonic(),display.framesVisible(),display.framesCompleted(),
                display.framesMissed(),display.gapsOver25ms(),display.framesWithoutTimestamp(),
                video.number,video.skipped,video.idle)

    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True,args=['--no-proxy-server','--mute-audio'])
        page=b.new_page()
        page.on('pageerror',lambda err:print('JS error',err))
        page.on('console',lambda m:print('Chrome',m.text))
        page.add_init_script("""const Base=window.RTCPeerConnection;
        window.RTCPeerConnection=class extends Base{constructor(opts){super(opts);window.testPC=this;}}""")
        page.goto(url)
        page.select_option('#job','2')
        page.fill('#name','Sword')
        page.click('#join')
        page.wait_for_function("document.querySelector('#seat').textContent.endsWith('P2')",timeout=18000)
        other=b.new_page()
        other.add_init_script("""const Base=window.RTCPeerConnection;
        window.RTCPeerConnection=class extends Base{constructor(opts){super(opts);window.testPC=this;}}""")
        other.goto(url)
        other.select_option('#job','10')
        other.fill('#name','Aco')
        if os.getenv('LAN_TREE_TEST'):
            other.select_option('#slot','3')
            other.fill('#name','Aco')
            other.click('#custom')
            for _ in range(9):other.click('[data-key=ArrowUp]')
            other.click('#next')
            other.wait_for_function("document.querySelector('#card').dataset.page==='skills'")
            other.keyboard.press('ArrowUp')
            other.click('#next')
            other.wait_for_function("document.querySelector('#card').dataset.page==='confirm'")
        other.click('#join')
        other.wait_for_function("document.querySelector('#seat').textContent.endsWith('P3')",timeout=18000)
        joined.set()
        page.wait_for_function("document.querySelector('video').videoWidth>0",timeout=18000)
        print('Chrome decoding video')
        if page.locator("video").evaluate("(v)=>v.muted"):page.click("#sound")
        assert go.wait(480)
        other.bring_to_front()
        other.wait_for_function("document.querySelector('#status').textContent==='Playing' && document.querySelector('video').videoWidth===1280",timeout=6000)
        other.keyboard.down('ArrowRight')
        other.wait_for_timeout(850)
        other.keyboard.up('ArrowRight')
        for tab in [other,page]:
            print('guest status',tab.text_content('#seat'),tab.text_content('#save'))
            assert tab.text_content('#save')=='Saved on Mac'
        page.bring_to_front()
        page.wait_for_function("document.querySelector('#status').textContent==='Playing'",timeout=3000)
        for tab in [page,other]:tab.evaluate("""()=>{const v=document.querySelector('video');window.sample=()=>{const q=v.getVideoPlaybackQuality();return [performance.now(),q.totalVideoFrames,q.droppedVideoFrames]};window.begin=sample();window.historySamples=[];window.timer=setInterval(()=>historySamples.push(sample()),1000)}""")
        before=counters()
        for tab in [page,other]:
            tab.evaluate('''async()=>{window.inbound=async()=>{const s=[...(await testPC.getStats()).values()].find(x=>x.type==='inbound-rtp'&&x.kind==='video');
              return [s.framesDecoded,s.freezeCount,s.totalFreezesDuration,s.jitterBufferDelay,s.jitterBufferEmittedCount]};
              window.baseStats=await inbound()}''')
        page.keyboard.down('ArrowRight')
        page.wait_for_timeout(620)
        page.keyboard.up('ArrowRight')
        for i in range(37 if rider else 27):
            page.keyboard.press('z',delay=55)
            page.wait_for_timeout(350)
        for i,tab in enumerate([page,other],2):print('Battle playback',i,tab.evaluate("""()=>{const [t,n,d]=sample(),[start,frames,drops]=begin;return {fps:(n-frames-d+drops)*1000/(t-start),drops:d-drops,elapsed:t-start}}"""))
        after=counters()
        for i,tab in enumerate([page,other],2):
            print('Per-second drops',i,tab.evaluate("""()=>{clearInterval(timer);let last=begin[2];return [...historySamples,sample()].map(a=>{let n=a[2]-last;last=a[2];return n})}"""))
        dt,visible,completed,missed,gaps,unknown,sent,skipped,idle=[b-a for a,b in zip(before,after)]
        print('Metal visible/completed fps, missed, >25ms, no timestamp',round(visible/dt,2),round(completed/dt,2),missed,gaps,unknown)
        print('Sender fps/missed/idle',round(sent/dt,2),skipped,idle)
        for i,tab in enumerate([page,other],2):
            print('Guest decoded/freezes/frozen seconds/buffer ms',i,tab.evaluate('''async()=>{
              const [n,f,t,d,m]=(await inbound()).map((x,i)=>x-baseStats[i]);return [n,f,t,d*1000/m]}'''))
        stats=page.evaluate("""async()=>{const v=document.querySelector('video');
          const a=v.srcObject.getAudioTracks()[0];
          return [v.videoWidth,v.videoHeight,v.getVideoPlaybackQuality().totalVideoFrames,a?.readyState]}""")
        for i,tab in enumerate([page,other],2):print("WebRTC video",i,tab.evaluate("""async()=>{const s=[...(await testPC.getStats()).values()].find(x=>x.type==='inbound-rtp'&&x.kind==='video');return [s.framesDecoded,s.framesDropped,s.framesPerSecond,s.freezeCount,s.jitterBufferDelay/s.jitterBufferEmittedCount]}"""))
        audio=page.evaluate("""async()=>[...(await testPC.getStats()).values()].find(s=>s.type==='inbound-rtp'&&s.kind==='audio')""")
        print('Audio packets',audio.get('packetsReceived'),audio.get('totalSamplesReceived'))
        energy=audio.get('totalAudioEnergy')
        print('Chrome media',stats,'audio energy',energy)
        assert energy and energy>0
        assert stats[:2]==[1280,960] and stats[2]>15 and stats[3]=='live'
        if rider:
            b.close()
            done.set()
            return
        page.click('#fullscreen')
        page.wait_for_function('!!document.fullscreenElement')
        assert page.locator('video').evaluate('(v)=>Math.abs(v.clientWidth/v.clientHeight-4/3)<.005')
        page.locator('video').screenshot(path='work/lan60/browser-hd.png')
        page.evaluate('document.exitFullscreen()')
        pause.set()
        page.wait_for_function("document.querySelector('#status').textContent.startsWith('Waiting')",timeout=16000)
        page.wait_for_function("document.querySelector('#status').textContent==='Playing'",timeout=16000)
        print('PASS host pause and resume')
        page.click('#join')
        page.wait_for_timeout(500)
        page.click('#join')
        page.wait_for_function("document.querySelector('#status').textContent==='Playing'",timeout=4000)
        page.keyboard.press('c',delay=140)
        print('PASS guest leave and rejoin')
        page.evaluate("window.oldPC=testPC;oldPC.close();oldPC.onconnectionstatechange()")
        page.wait_for_function("testPC!==oldPC && document.querySelector('#status').textContent==='Playing'",timeout=12000)
        print('PASS automatic reconnection')
        page.click('#join')
        b.close()
        done.set()
