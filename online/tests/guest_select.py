"""Drive both EX3 guest menus on a loopback internet room."""
import ctypes
from online.lan import Room
from online.players import Profiles
from playwright.sync_api import sync_playwright
room=Room(ctypes.CDLL('work/lan60/ex3window.dylib'),'127.0.0.1',True)
profiles=Profiles(room,True)
room.internet=True
room.start()
room.origin=f'http://127.0.0.1:{room.port}'
try:
 with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True)
    pages=[]
    for index,job in enumerate((7,10)):
        page=b.new_page()
        pages.append(page)
        page.set_default_timeout(6500)
        page.on('pageerror',lambda err:print('JS error',err))
        page.goto(room.origin+'/?room='+room.token)
        page.wait_for_selector('#card')
        page.select_option('#job',str(job))
        page.select_option('#slot',str(2+index))
        page.fill('#name',['Mage','Aco'][index])
        page.wait_for_function("document.querySelector('#card').dataset.job==='%d-%d'"%(job,index+2))
        page.wait_for_function('document.querySelector("#card").naturalWidth===640')
        if not index:page.screenshot(path='work/pre-party/guest.png',full_page=True)
        page.click('#custom')
        page.click('[data-key=ArrowUp]')
        page.click('#moves')
        page.click('#moves')
        page.click('#next')
        page.wait_for_function('document.querySelector("#status").textContent.startsWith("Use arrows")')
        page.wait_for_function("document.querySelector('#card').dataset.page==='skills'")
        page.keyboard.press('ArrowUp')
        page.click('#next')
        page.wait_for_function('document.querySelector("#status").textContent==="Review your character"')
        page.click('#join')
        page.wait_for_selector('#remote')
        c=room.seats[index].choice
        print('Choice',c.job,c.name,c.slot,c.build)
        assert c.job==job and c.slot==index+2 and c.build[0]==(2,1,1,1,1,1) and len(c.build[1])==1
    for page in pages:page.click('#join')
    b.close()
finally:room.stop()
