"""Exercise manual link fallback and automatic join against a localhost-only room."""
from online.lan import Room
from playwright.sync_api import sync_playwright
import ctypes,sys,subprocess
from online.bonjour import advertise
lan="--lan" in sys.argv
ip=subprocess.check_output(["/usr/sbin/ipconfig","getifaddr","en0"],text=True).strip() if lan else "127.0.0.1"
room=Room(ctypes.CDLL('work/lan60/ex3window.dylib'),ip,True)
room.start()
if lan:
    room.alias=advertise(ip)
    assert room.alias=='rbo.local'

with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True)
    page=b.new_page()
    page.goto(f'http://{room.alias or ip}:8765/')
    page.fill('#secret','x'*24)
    page.click('#join')
    page.wait_for_function("document.querySelector('#status').textContent==='Wrong code or expired link'",timeout=4000)
    page.fill('#secret',room.pin[:3]+' '+room.pin[3:])
    page.press('#secret','Enter')
    page.wait_for_function("document.querySelector('video').videoWidth>0",timeout=7000)
    print('PASS manual code, rejection, automatic join, incoming video')
    page.click('#join')
    b.close()

room.stop()
