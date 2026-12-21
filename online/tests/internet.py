import ctypes,time
from playwright.sync_api import sync_playwright
from online.lan import Room
room=Room(ctypes.CDLL('work/lan60/ex3window.dylib'),'127.0.0.1',True)
room.internet=True
room.start()
room.origin=f'http://127.0.0.1:{room.port}'
try:
 with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True)
    pages=[]
    for index in (1,2):
        page=b.new_page()
        pages.append(page)
        page.on('pageerror',lambda err:print(err))
        page.goto(room.origin+'/?room='+room.token)
        for origin,token in ((room.origin,room.pin),('https://example.invalid',room.token)):
            assert page.request.post(room.origin+'/offer',headers={'Origin':origin,'Authorization':token}).status==403
        if index==1:
            page.click('summary')
            page.fill('#profileKey','a'*48)
        page.click('#join')
        page.wait_for_function("document.querySelector('#seat').textContent.includes('P'+%d)"%(index+1),timeout=5000)
        page.wait_for_function("document.querySelector('#remote')?.dataset.decoded==='yes'",timeout=5000)
        seat=room.seats[index-1]
        page.wait_for_function("document.querySelector('#remote')?.dataset.audio==='scheduled'",timeout=5000)
        if index==1:
            import hashlib
            assert seat.choice.owner==hashlib.sha256(b'a'*48).hexdigest()
        guards=[0]*3
        seat.sample(True,guards)
        page.wait_for_function("document.querySelector('#status').textContent==='Playing'",timeout=5000)
        page.keyboard.down('z')
        for _ in range(80):
            if seat.sample(True,guards)&16:break
            time.sleep(.01)
        else:raise AssertionError('no attack')
        page.keyboard.up('z')
        print('PASS remote guest',index+1)
    for page in pages:page.click('#join')
    b.close()
finally:room.stop()
