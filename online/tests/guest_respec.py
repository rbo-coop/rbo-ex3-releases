"""Two isolated browsers, real EX3 codec, loopback-only network."""
import ctypes, os, time, struct, threading, concurrent.futures
from pathlib import Path
from online.lan import Room
from online.players import Profiles
from online.select_ui import data
from playwright.sync_api import sync_playwright

def browsers(room, joined):
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        pages=[]
        for i in range(2):
            page=browser.new_page()
            page.set_default_timeout(9000)
            page.on('pageerror',lambda e:print('JS error',e))
            page.on('response',lambda r:print('build error',r.status) if r.url.endswith('/build') and not r.ok else None)
            page.goto(room.origin+'/?room='+room.token)
            page.fill('#name','Player'+str(i+2))
            page.click('#join')
            page.wait_for_function(f"document.querySelector('#seat').textContent.includes('P{i+2}')")
            pages.append(page)
        joined.set()
        for page in pages:
            page.click('#checkStatus')
            page.wait_for_selector('#buildDialog[data-page=status]')
            assert '12 status pts' in page.inner_text('#buildInfo')
        pages[0].click('#buildMoves')
        pages[0].wait_for_selector('#buildDialog[data-page=moves]')
        pages[0].click('#buildBack')
        pages[0].wait_for_selector('#buildDialog[data-page=status]')
        room.phase='Stage map'
        for i,page in enumerate(pages):
            if i:page.keyboard.press('ArrowRight')
            page.keyboard.press('ArrowDown')
            page.wait_for_function("document.querySelector('#buildInfo').textContent.startsWith('14 ')")
            page.keyboard.press('ArrowRight')
            page.keyboard.press('ArrowUp')
            page.click('#buildNext')
            page.wait_for_selector('#buildDialog[data-page=skills]')
            page.keyboard.press('ArrowDown')
            page.wait_for_function("document.querySelector('#buildInfo').textContent.includes('3 skill')")
            page.keyboard.press('ArrowLeft')
            page.keyboard.press('ArrowLeft')
            page.keyboard.press('ArrowLeft')
            page.keyboard.press('ArrowUp')
            page.keyboard.press('s')
            page.click('#buildNext')
            page.wait_for_selector('#buildDialog[data-page=confirm]')
            page.click('#buildNext')
            page.wait_for_selector('#buildDialog',state='hidden')
            assert 'Build saved' in page.inner_text('#status')
        pages[0].click('#checkStatus')
        pages[0].wait_for_selector('#buildDialog[data-page=status]')
        pages[0].keyboard.press('ArrowDown')
        pages[0].keyboard.press('Escape')
        pages[0].wait_for_selector('#buildDialog',state='hidden')
        room.phase='Playing'
        for page in pages:page.wait_for_selector('#checkStatus',state='hidden')
        browser.close()

def verify(g):
    g.update(job=2,guest_jobs=[None,None],decoded=g['gate']+0xd000,scratch=g['save_root']/'chr_data30.sv4')
    room=Room(ctypes.CDLL('work/lan60/ex3window.dylib'),'127.0.0.1',True)
    profiles=Profiles(room,True)
    assert g["call"](0x455770)==1
    assert g["read"](0x2512614+36,2)==(2,3)
    room.internet=os.getenv('TEST_LAN')!='1'
    room.start()
    room.origin=f'http://127.0.0.1:{room.port}'
    joined=threading.Event()
    try:
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            future=pool.submit(browsers,room,joined)
            while not joined.wait(.05):
                if future.done():future.result()
            profiles.begin(g)
            for slot,(_,raw) in profiles.active.items():
                addr=g['call'](0x4562e0,slot)
                g['u'].mem_write(addr,raw)
                g['put'](addr+0x38,12)
                g['put'](addr+0x504,2)
                g['put'](addr+0x508,456+slot)
            profiles.checkpoint(g)
            profiles.end(g['guest_jobs'])
            room.phase='Tavern'
            while not future.done():
                profiles.builds.pump(g)
                time.sleep(.01)
            future.result()
            profiles.begin(g)
            for slot in (1,2):
                choice,raw=profiles.active[slot]
                stats=struct.unpack_from('<7I',raw,0x20)
                print(choice.name,stats)
                assert stats==((9,11,9,9,9,9,11) if slot==1 else (10,9,10,9,9,9,12))
                assert struct.unpack_from('<2I',raw,0x504)==(2,456+slot)
                assert struct.unpack_from('<I',raw,0x54+4*5)[0]==0
                assert profiles.runners[slot][1].map=={512:10}
            print('PASS two separate guest builds, earned points, skill refund, cancel, XP and next-stage reload')
    finally:
        room.stop()
        profiles.temp.cleanup()

os.environ.pop('EX3_LIVE',None)
src=Path('outputs/Native Source/ex3host.py').resolve()
mark=' if read(0xb07958)[0]==0:assert call(0x435ae0)==1\n'
code=src.read_text()
assert code.count(mark)==1
exec(compile(code.replace(mark,mark+' verify(globals())\n raise SystemExit\n'),str(src),'exec'),
     dict(__file__=str(src),__name__='__main__',verify=verify))
