"""Dedicated launcher. Adapt only the in-memory copy of the offline host."""
import ctypes as c, gc, os, sys, ipaddress, subprocess, threading, time
for _st in (sys.stdout, sys.stderr):
    if hasattr(_st, 'reconfigure'):
        try: _st.reconfigure(encoding='utf-8', errors='replace')
        except Exception: pass
from pathlib import Path
standby=sys.argv[1:]==['--standby']
try:
    from online.lan import Room
    from online.players import Profiles
    from online.opening import play as opening
except ImportError:
    if standby:raise SystemExit(77)
    raise

class _NoopSeat:
    choice=None;pc=None;session=None
class _NoopBuilds:
    def pump(self,g):return ()
class _NoopLan:
    is_noop=True;phase='Title';stage_name='';code='';pin='';last_result='';internet=False
    seats=(_NoopSeat(),_NoopSeat())
    def inputs(self,active,pads,party,guard_ticks,window):
        for i in range(len(party)):pads[i]=window.guestPad(i+1)
    def finish(self,guard_ticks):pass
    def bump_room(self):pass
    def thaw(self,phase='Stage map'):pass
    def stop(self):pass
class _NoopGuests:
    is_noop=True;active=set();builds=_NoopBuilds()
    def pad(self,slot,bits,read,mem):return bits
    def begin(self,g):pass
    def checkpoint(self,g):pass
    def end(self,guest_jobs):pass

src=Path('outputs/Native Source').resolve()
sys.path.insert(0,str(src))
skills=sys.argv[1:]==["--test-skills"]
test=skills or sys.argv[1:] in (['--test'],['--test-lan'],['--test-online'])
for k in list(os.environ):
    if k.startswith('EX3_'):del os.environ[k]
os.environ['EX3_LIVE']='play'
_LIB_EXT='dll' if sys.platform=='win32' else 'dylib'
lib=c.CDLL(str(Path(f'work/lan60/ex3window.{_LIB_EXT}').resolve()))
internet=sys.argv[1:] in (['--online'],['--test-online'])
def address(is_internet=None):
    if is_internet is None:is_internet=internet
    if is_internet:return "127.0.0.1"
    if skills or sys.argv[1:]==['--test']:return '127.0.0.1'
    if sys.platform=='win32':
        import socket
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            try:
                s.connect(('8.8.8.8',80))
                cand=s.getsockname()[0]
            finally:s.close()
            ip=ipaddress.IPv4Address(cand)
            if ip.is_private and not ip.is_loopback:return str(ip)
        except OSError:pass
        raise SystemExit('Connect to a private Wi-Fi or Ethernet LAN first.')
    for interface in ('en0','en1','en2','en3','en4','en5','en6','en7'):
        r=subprocess.run(['/usr/sbin/ipconfig','getifaddr',interface],capture_output=True,text=True)
        if r.returncode:continue
        ip=ipaddress.IPv4Address(r.stdout.strip())
        if any(ip in ipaddress.ip_network(n) for n in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')):
            return str(ip)
    raise SystemExit('Connect to a private Wi-Fi or Ethernet LAN first.')
lib.selectDisplayMode(2)
_active_room=None
_active_listing=None
room=None
listing=None
url=''
def _create_session(is_internet):
    global _active_room,_active_listing
    r=None;lst=None
    if is_internet and hasattr(lib,'scheduleOnlineFrames'):
        lib.scheduleOnlineFrames()
    try:
        r=Room(lib,address(is_internet),test)
        r.internet=is_internet
        r.start()
        if is_internet:
            from online.relay import expose
            r.origin=expose(r.port)
        # Pinggy's Enter site button reloads the current URL. A #fragment makes that
        # reload stay on the caution page, so the room token has to travel in ?room=.
        u=(r.origin or f'http://{r.ip}:8765')+'/?room='+r.token
        if is_internet and not test:
            import json as _json
            cfg_file=Path('work/lan60/create_room.json')
            r_name,r_pass,r_pub='EX3 Room','',True
            if cfg_file.is_file():
                try:
                    rcfg=_json.loads(cfg_file.read_text(encoding='utf-8'))
                    r_name=str(rcfg.get('name') or 'EX3 Room')[:24]
                    r_pass=str(rcfg.get('password') or '')[:32]
                    r_pub=bool(rcfg.get('is_public',True))
                except Exception:pass
                try:cfg_file.unlink()
                except OSError:pass
            from online.directory import Listing
            lst=Listing(r,u)
            code=lst.start(r_name,r_pass,r_pub)
            if code and lst.base:
                u=f'{lst.base}/r/{code}/?room={r.token}'
        _active_room=r;_active_listing=lst
        return r,lst,u
    except BaseException:
        if lst:
            try:lst.stop()
            except Exception:pass
        if r:
            try:r.stop()
            except Exception:pass
        if is_internet:
            try:
                from online.relay import stop_current
                stop_current()
            except Exception:pass
        raise

if standby:
    room=_NoopLan()
else:
    if internet:
        lib.scheduleOnlineFrames()
    try:
        room,listing,url=_create_session(internet)
    except (RuntimeError,SystemExit) as e:
        print(f'[online] startup failed: {e}',file=sys.stderr,flush=True)
        if not test:
            lib.lanError((str(e)+' Close any previous game host and try again.').encode())
            raise SystemExit(76)
        raise
path=src/'ex3host.py'
code=path.read_text()
def edit(a,b):
    global code
    assert code.count(a)==1,a
    code=code.replace(a,b)
edit("work/f'ex3window.{_LIB_EXT}'","work/'lan60'/f'ex3window.{_LIB_EXT}'")
# EX3 can apply skills during creation, before its battle setup has run.
# Load SkillEffect.fob and initialize the game's own 500-entry effect pool.
edit(' def prepare_graphics():', ''' def prepare_graphics():
  if not read(0x251fcc4)[0]:
   if call(0x4624b0)!=1 or not read(0x251fcd0)[0]:
    raise RuntimeError('EX3 could not initialize character skill effects')
   print('EX3 creation skill effects ready')''')
edit('for i in range(len(party)):pads[i]=window.guestPad(i+1)', 'lan.inputs(not (key&0x50100 or read(0x2563c18)[0]),pads,party,guard_ticks,window)')
edit("print('battle mode returned',result,n)", "lan.last_result='clear' if result==6 else ('defeat' if result in (2,5,7,8,9) else 'arena');lan.finish(guard_ticks);lan.bump_room();print('battle mode returned',result,n)")
edit('    bits=pads[slot-1]', '    bits=guests.pad(slot,pads[slot-1],read,u)')
# A network seat overrides a hotseat guest for this stage only. Its progress
# must never flow back into that local save or its cached decoded record.
edit('  for party_slot,job_id,path in guest_save:', '''  for party_slot,job_id,path in guest_save:
   if party_slot in guests.active:continue''')
edit('   if slot<=len(hotseat_records):hotseat_records', '   if slot not in guests.active and slot<=len(hotseat_records):hotseat_records')
edit(' def start_party():\n  original=[]', """ def start_party():
  original=[]
  guests.begin(globals())""")
edit('   if j!=job:\n    try:', """   if slot in guests.active:
    data=guests.active[slot][1]
   elif j!=job:
    try:""")
edit('   checkpoint(None if call(0x433fb0) else cursor)\n   assert read(0xbc7dfc)', '   checkpoint(None if call(0x433fb0) else cursor)\n   guests.checkpoint(globals())\n   assert read(0xbc7dfc)')
edit('     if persist and n%300==299:checkpoint()', """     if n%300==299:
      if persist:checkpoint()
      guests.checkpoint(globals())""")
edit('    if interactive and result!=6:', """    if interactive:guests.checkpoint(globals())
    if interactive and result!=6:""")
edit(' def end_party(original):', """ def end_party(original):
  guests.checkpoint(globals())
""")
edit(' def enter_tavern_mode():','  guests.end(guest_jobs)\n def enter_tavern_mode():')
edit('    menu_music("stage_select")','    lan.thaw()\n    menu_music("stage_select")')
edit('  previous_arena_key=0','  lan.thaw("Arena list")\n  waiting_arena_builds=()\n  previous_arena_key=0')
edit('  menu_music("chara_select")','  lan.thaw("Character creation")\n  menu_music("chara_select")')
edit('  menu_music("sakaba")\n  show_page','  lan.thaw("Lobby")\n  menu_music("sakaba")\n  show_page')
# Pump guest edits on the game thread even when the host is editing too.
# Keep online guests loaded through the tavern defeat animation so EX3 awards
# post-death XP and level-ups to every party member, then save before Check Status opens.
edit('    if hub==4:checkpoint()', '    if hub==4:\n     checkpoint()\n     guests.checkpoint(globals())\n     lan.thaw("Tavern")')
edit('   if key<0:checkpoint();raise SystemExit\n   if key&0x10000:\n    time.sleep(0.016);t_deadline=time.monotonic();continue\n   key&=~0x20000\n   if check_status(key,b"Tavern', '   if key<0:checkpoint();guests.checkpoint(globals());raise SystemExit\n   if key&0x10000:\n    time.sleep(0.016);t_deadline=time.monotonic();continue\n   key&=~0x20000\n   if check_status(key,b"Tavern')
edit('   if lobby==3:checkpoint();raise SystemExit(73)\n   if lobby==2:\n    print("tavern returned', '   if lobby==3:checkpoint();guests.checkpoint(globals());raise SystemExit(73)\n   if lobby==2:\n    print("tavern returned')
edit('   bits=window.pollKeys()\n   if bits<0:checkpoint();raise SystemExit\n   if bits&0x40000:', '''   guests.builds.pump(globals())
   bits=window.pollKeys()
   if bits<0:checkpoint();raise SystemExit
   if bits&0x40000:''')
for menu in ('Lobby', 'Tavern'):
    line='   if check_status(key,b"'+menu
    edit(line,'   guests.builds.pump(globals())\n'+line)
edit('    previous_map_key=0', '    waiting_builds=()\n    previous_map_key=0')
edit('     if wait_release:', '''     editors=guests.builds.pump(globals())
     if editors!=waiting_builds:
      waiting_builds=editors
      if editors:window.caption(("Waiting for "+", ".join("P"+str(i) for i in editors)+" to finish Check Status").encode())
      else:party_caption()
     if editors:
      if (key&16) and not (previous_map_key&16) and hasattr(window,'showToast'):
       window.showToast(("Waiting for "+", ".join("P"+str(i) for i in editors)+" to finish Check Status").encode())
      key&=~16
      wait_release=True
     if wait_release:''')
edit('     if result==2 or read(0x2553b80)[0]==3:break','''     if result==2 or read(0x2553b80)[0]==3:
      lan.phase="Loading stage"
      break''')
edit('    if wait_arena_release:', '''    editors=guests.builds.pump(globals())
    if editors!=waiting_arena_builds:
     waiting_arena_builds=editors
     if editors:window.caption(("Waiting for "+", ".join("P"+str(i) for i in editors)+" to finish Check Status").encode())
     else:party_caption()
    if editors:
     if (key&16) and not (previous_arena_key&16) and hasattr(window,'showToast'):
      window.showToast(("Waiting for "+", ".join("P"+str(i) for i in editors)+" to finish Check Status").encode())
     key&=~16
     wait_arena_release=True
    if wait_arena_release:''')
edit('     print(\'PASS: EX3 arena list confirmed stage\',selected)', '''     lan.phase="Loading stage"
     print('PASS: EX3 arena list confirmed stage',selected)''')
use_native=os.getenv('EX3_NATIVE','1')!='0' and Path('work/ex3_native.'+('dll' if os.name=='nt' else 'dylib')).is_file()
native_motion=(not use_native) and os.getenv('LAN_MOTION','1')!='0' and Path('work/lan60/motion.dylib').is_file()
if native_motion:
    edit("pe=pefile.PE(data=exe)", """if hashlib.sha256(exe).hexdigest() not in ('7126d21bc8fa672dca1fbc660c19dc09b2c3a4866334baae18db016f39d6edb5','05b14b047e49dabb026c96150f8d5aab497d20d9b2d52f5e59a8aef1af5b8dc0'):
 raise ValueError('LAN drawing hooks require the EX3 v4.000 build')
pe=pefile.PE(data=exe)""")
    edit('  assert mathlib.installMath(u._uch)==0',"""  assert mathlib.installMath(u._uch)==0
  motion=c.CDLL(str(work/'lan60/motion.dylib'))
  motion.installMotion.argtypes=[c.c_void_p]
  assert motion.installMotion(u._uch)==0
  # FISTTP truncates directly without toggling the x87 rounding mode.
  assert bytes(u.mem_read(0x47c4ec,6))==bytes.fromhex('55 8b ec 83 c4 f4')
  u.mem_write(0x47c4ec,bytes.fromhex('83 ec 08 dd 0c 24 58 5a c3'))""")
if native_motion and os.getenv('LAN_MAP','1')!='0' and Path('work/lan60/mapped.dylib').is_file():
    edit('base=pe.OPTIONAL_HEADER.ImageBase',"""import ctypes as ramct, mmap
ramlib=ramct.CDLL('work/lan60/mapped.dylib')
ramlib.shareRegion.argtypes=[ramct.c_void_p,ramct.c_uint,ramct.c_uint,ramct.c_uint,ramct.c_void_p]
backing=[]
def map_fixed(address,length):
 pages=mmap.mmap(-1,length,flags=mmap.MAP_ANON|mmap.MAP_PRIVATE)
 pointer=ramct.addressof(ramct.c_char.from_buffer(pages))
 u.mem_map_ptr(address,length,UC_PROT_ALL,pointer)
 assert ramlib.shareRegion(u._uch,len(backing),address,length,pointer)==0
 backing.append(pages)
base=pe.OPTIONAL_HEADER.ImageBase""")
    for start in ('base,','stack-0x100000,','0x2572000,','heap_base,','heap2,'):
        edit('u.mem_map('+start,'map_fixed('+start)
    edit('mathlib=c.CDLL(str(work/"math.dylib"))','mathlib=ramlib')
    edit("motion=c.CDLL(str(work/'lan60/motion.dylib'))","motion=ramlib")
    if os.getenv('LAN_SPRITES','1')!='0':
        edit('  assert motion.installMotion(u._uch)==0',"""  assert motion.installMotion(u._uch)==0
  motion.installSpritePass.argtypes=[c.c_void_p]
  assert motion.installSpritePass(u._uch)==0""")
    # buildBatch consumes these fixed pools synchronously while EX3 is stopped.
    # The output slab owns a copy of each emitted command.
    edit('  quads=u.mem_read(0x4d7e08,size) if size else bytearray()', """  pool=memoryview(backing[0])
  def borrow(address,amount):
   offset=address-base
   assert offset>=0 and 0<=amount<=len(pool)-offset
   return pool[offset:offset+amount]
  quads=borrow(0x4d7e08,size)""")
    for line in ('tris=u.mem_read(0x4b7e50,tri_count*100)','quad2=u.mem_read(0x4b91d8,quad2_count*252)',
                 'state=u.mem_read(0x4a6500,state_count*36)','toggle=u.mem_read(0x803dc0,toggle_count*24)',
                 'heads=u.mem_read(0x7662d0,3072)'):
        edit(line,line.replace('u.mem_read','borrow'))
def _save_dir(name):
    return (Path('work')/'lan'/name) if os.getenv('RBO_ONLINE_MODE') else (Path('work')/name)
def stop_online_session():
    global _active_room,_active_listing,room,listing
    if _active_listing:
        try:_active_listing.stop()
        except Exception:pass
        _active_listing=None
    if _active_room:
        try:_active_room.stop()
        except Exception:pass
        _active_room=None
    try:
        from online.relay import stop_current
        stop_current()
    except Exception:pass
    os.environ.pop('RBO_ONLINE_MODE',None)
    room=_NoopLan();listing=None
    scope['lan']=room;scope['guests']=_NoopGuests();scope['invitation']=None
    if hasattr(lib,'setPartyStatus'):
        try:lib.setPartyStatus(b'')
        except Exception:pass
def start_online_session(mode):
    global room,listing,url,internet
    stop_online_session()
    is_net=(mode=='online')
    internet=is_net
    r,lst,u=_create_session(is_net)
    from online.bonjour import advertise
    r.alias=None if is_net else advertise(r.ip)
    inv_label=f'Code: {r.code}' if r.code else f'{r.alias or r.ip}:8765'
    inv=f'{u}\n{inv_label}\n{r.pin}'.encode()
    os.environ['RBO_ONLINE_MODE']=mode
    room=r;listing=lst;url=u
    scope['lan']=r;scope['guests']=Profiles(r,False);scope['invitation']=inv
    r.phase='Title'
    return r,inv
scope=dict(__file__=str(path),__name__='__main__',lan=room,guests=_NoopGuests() if standby else Profiles(room,test),opening=opening,_save_dir=_save_dir,start_online_session=start_online_session,stop_online_session=stop_online_session)
if test:
    edit('  submit_passes()\n  return draw_queue(scale=scale)',"""  global submit_end
  submit_passes()
  submit_end=time.perf_counter()
  return draw_queue(scale=scale)""")
    edit('    for n in range(limit):' ,'    timings=[0.0]*5\n    for n in range(limit):\n     t0=time.perf_counter()')
    edit('     t0=time.perf_counter()', '     t0=time.perf_counter()\n     if n%120==0:cpu_start=time.thread_time()')
    edit('     result=update_battle(key)','     t1=time.perf_counter()\n     result=update_battle(key)')
    edit('      buf,count=battle_frame(scale)','      t2=time.perf_counter()\n      buf,count=battle_frame(scale)')
    edit('       window.presentSized(buf,scale)', '''       t3=time.perf_counter()
       window.presentSized(buf,scale)
       t4=time.perf_counter()
       if n==0:intervals=[]
       else:intervals.append((t4-last_present)*1000)
       last_present=t4
       if len(intervals)==120:
        print("Host fps, p95 ms, frames >20ms",round(120000/sum(intervals),2),round(sorted(intervals)[113],2),sum(x>20 for x in intervals))
        intervals.clear()
       for k,dt in enumerate((t1-t0,t2-t1,submit_end-t2,t3-submit_end,t4-t3)):timings[k]+=dt
       if n%120==119:
        print("Main CPU ms per frame",round((time.thread_time()-cpu_start)*1000/120,2))
        print("ms input/update/submit/raster/present",[round(t*1000/120,2) for t in timings])
        timings=[0.0]*5''')
    if os.getenv('LAN_RIDER')=='1':
        from online.tests import rider
        scope['rider']=rider
        edit('    start=time.monotonic();deadline=start;shown=0','    rider.approach(globals())\n    start=time.monotonic();deadline=start;shown=0')
        edit('     t1=time.perf_counter()', '     if not key&256:key=rider.fight(read,actor,n)\n     t1=time.perf_counter()')
    if os.getenv('LAN_FAST_TEST'):
        print('Main thread interactive QoS',c.CDLL(None).pthread_set_qos_class_self_np(0x21,0))
    os.environ.update(EX3_SWORD='1',EX3_PARTY_TEST='1',EX3_TEST_MUTE='1')
    if skills:os.environ['EX3_MANUAL_TEST']='1'
    from online.tests.browser import exercise, check, done, joined, pause
    if internet:from online.tests.wan import exercise
    runner=src/'test-window.py'
    setup=runner.read_text().split('def openlib(path,*args,**kw):')[0]
    exec(compile(setup,str(runner),'exec'),scope)
    edit('  window.openWindow()', '  window.openWindow()\n  assert opening(window)>0\n  lan.phase="Title"')
    class Test(scope['TestWindow']):
        def testClear(self,n,call,read,decoded):
            check(n,read)
            return False
        def pollKeys(self):
            if getattr(self,'mapTicks',0)==134:
                assert joined.wait(200 if internet else 25),'Browser guests did not connect'
            if failed.is_set():raise RuntimeError("Guest test failed")
            key=super().pollKeys()
            if self.name.startswith(b'EX3 opening'):
                return 16 if self.i==100 else 0
            if skills:
                if self.name.startswith(b'Choose class'):
                    return self.i%2 if self.i<=16 else 16
                if self.name.startswith(b'Character '):
                    state=scope['field'](0x44)[0]
                    if state!=getattr(self,'last_page',None):
                        self.last_page,self.ticks=state,0
                    self.ticks+=1
                    if state==6 and self.ticks==75:
                        assert scope['read'](0x25109c8)[0]==10
                        self.skill_attempt=True
                        return 1
                    return 16 if self.ticks%120==0 else 0
                if self.name.startswith(b'Choose stage') and self.i==1:
                    assert self.skill_attempt
                    print('PASS class 10 skill selection through lobby to map')
            if self.name.startswith(b'Choose stage') and key==0x100000:return 0
            if self.name.startswith(b'RBO EX3'):
                if pause.is_set() and not hasattr(self,'paused_at'):self.paused_at=self.i
                if self.i-getattr(self,'paused_at',-100) in (0,70):return 0x10000
                if key<0 and not done.is_set() and self.i<2400:return 0
            return key
    real=c.CDLL
    def wrap(p,*args,**kw):
        obj=real(p,*args,**kw)
        return Test(obj) if str(p).endswith('ex3window.dylib') else obj
    c.CDLL=wrap
    failed=threading.Event()
    def drive():
        try:exercise(url,lib,room.video)
        except Exception:
            failed.set()
            joined.set()
            raise
    threading.Thread(target=drive,daemon=True).start()
else:
    edit('   if j is None:label="off"', """   choice=lan.seats[i].choice
   if choice:
    title=ex3ui.data.class_name(choice.job)
    label=f"{choice.name} {title}"
   elif j is None:label="off" """)
    edit('     previous_map_key=key', """     roster=tuple(s.choice for s in lan.seats)
     if roster!=getattr(party_caption,"roster",None):
      party_caption.roster=roster
      party_caption()
     _sname=f"Stage {read(0xb07948)[0]+1}"
     if _sname!=lan.stage_name:lan.stage_name=_sname
     previous_map_key=key""")
    edit('    previous_arena_key=key', """    roster=tuple(s.choice for s in lan.seats)
    if roster!=getattr(party_caption,"roster",None):
     party_caption.roster=roster
     party_caption()
    _aname=f"Arena {read(0xb07948)[0]+1}"
    if _aname!=lan.stage_name:lan.stage_name=_aname
    previous_arena_key=key""")

    for q in ("'characters'",'"characters"',"'stage-clears'"):
        code=code.replace('work/'+q,f'_save_dir({q})')
    if sys.stdout.isatty() and not internet and not standby:print('Private LAN invitation. Share only with your guest on trusted Wi-Fi.\n'+url,flush=True)
    if standby:
        scope['invitation']=None
    else:
        from online.bonjour import advertise
        room.alias=None if internet else advertise(room.ip)
        inv_label=f'Code: {room.code}' if room.code else f'{room.alias or room.ip}:8765'
        scope['invitation']=f'{url}\n{inv_label}\n{room.pin}'.encode()
    edit('  window.openWindow()', '  if not globals().get("_reused_window"):window.openWindow()\n  if invitation:window.inviteLAN(invitation)\n  if not os.getenv("LAN_RETURN_TITLE") and not getattr(lan,"is_noop",False):opening(window)\n  if hasattr(lan,"thaw"):lan.thaw("Title")\n  else:lan.phase="Title"')
    print('Press Command-I to copy the invitation. Host controls menus. Guests choose their own characters. Keep the game focused. Close the game to stop sharing.',flush=True)
    if not standby:
        log=open('work/lan60/session.log','w',encoding='utf-8',errors='replace',buffering=1)
        try:os.chmod('work/lan60/session.log',0o600)
        except OSError:pass
        sys.stdout=log
# Optional presentation pacing (disabled by default so captured frames are
# pushed immediately to guests without adding 5-10.5 ms of pre-present sleep).
if os.getenv('LAN_PHASE','0')=='1' and os.name!='nt':
    edit('       window.presentSized(buf,scale)', """       until=deadline+(.0052 if fps120 else .0105)-time.monotonic()
       if n and until>0:time.sleep(until)
       window.presentSized(buf,scale)""")
_exit_code=0
try:
    exec(compile(code,str(path),'exec'),scope)
except SystemExit as e:
    _exit_code=e.code if isinstance(e.code,int) else (0 if e.code is None else 1)
    if not test:pass
    elif e.code not in (None,0):raise
except BaseException:
    stop_online_session()
    try:sys.stdout.flush();sys.stderr.flush()
    except Exception:pass
    raise
while not test and _exit_code==73:
    os.environ['LAN_RETURN_TITLE']='1'
    try:
        lib.stopCue(-2); lib.stopCue(-1)
        if hasattr(lib,'nameEntry'):lib.nameEntry(0)
        if hasattr(lib,'setFpsVisible'):lib.setFpsVisible(1)
        lib.caption(b"Returning to title...")
    except Exception:pass
    _cur_inv=scope.get('invitation')
    _cur_guests=scope.get('guests')
    if room is not None and not getattr(room,'is_noop',False):
        try:room.thaw('Title')
        except Exception:pass
    if _cur_guests is not None and hasattr(_cur_guests,'active'):
        try:
            _cur_guests.active.clear()
            _cur_guests.runners.clear()
            _cur_guests.last.clear()
            if hasattr(_cur_guests,'builds'):_cur_guests.builds.drafts.clear()
        except Exception:pass
    scope.clear()
    gc.collect()
    scope=dict(__file__=str(path),__name__='__main__',lan=room,guests=_cur_guests if (not getattr(room,'is_noop',False) and _cur_guests is not None) else _NoopGuests(),opening=opening,_save_dir=_save_dir,start_online_session=start_online_session,stop_online_session=stop_online_session,invitation=_cur_inv,_reused_window=lib)
    _exit_code=0
    try:
        exec(compile(code,str(path),'exec'),scope)
    except SystemExit as e:
        _exit_code=e.code if isinstance(e.code,int) else (0 if e.code is None else 1)
    except BaseException:
        stop_online_session()
        try:sys.stdout.flush();sys.stderr.flush()
        except Exception:pass
        raise
stop_online_session()
try:sys.stdout.flush();sys.stderr.flush()
except Exception:pass
if not test:
    os._exit(_exit_code)
if test:
    assert done.wait(3),'Chrome test incomplete'
    if internet:
        print('Remote Z input samples for P2/P3',room.test_attacks)
        assert all(room.test_attacks)
    check(-1,None)
