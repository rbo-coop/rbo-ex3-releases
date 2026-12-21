"""Per-seat build drafts. Only the game thread touches EX3 and save files."""
import asyncio, concurrent.futures, queue, secrets, time, unicodedata
from aiohttp import web

MENUS = ('Lobby', 'Tavern', 'Stage map', 'Arena list')
BUTTONS = (1,2,4,8,16,32,128,512,1024,2048,65536)


class Builds:
    def __init__(self, profiles):
        self.profiles = profiles
        self.room = profiles.room
        self.pending = queue.Queue(2)
        self.drafts = {}

    async def request(self, request):
        session = request.headers.get('Session','')
        seat = next((s for s in self.room.seats if session and s.session and secrets.compare_digest(s.session, session) and s.pc), None)
        if not seat:
            raise web.HTTPForbidden()
        if self.room.phase not in MENUS:
            raise web.HTTPConflict(text='Wait for the tavern or stage map.')
        try:
            body = await request.json()
            keys = body.get('keys', [])
            if not isinstance(keys,list) or len(keys)>32 or any(type(k)!=int or k not in BUTTONS for k in keys):
                raise ValueError
        except (ValueError, AttributeError, TypeError):
            raise web.HTTPBadRequest(text='Invalid build controls')
        if getattr(seat,'building',False):
            raise web.HTTPConflict(text='Build request in progress')
        future = concurrent.futures.Future()
        try:
            self.pending.put_nowait((seat,session,body.get('revision'),keys,future))
        except queue.Full:
            raise web.HTTPServiceUnavailable(text='Try again at the stage map')
        seat.building = True
        try:
            result,scene = await asyncio.wait_for(asyncio.wrap_future(future),5)
            if scene:
                from online.select_ui import png
                result['image'] = await asyncio.to_thread(png,scene)
            return web.json_response(result,headers={'Cache-Control':'no-store'})
        except (TimeoutError,ValueError,OSError) as error:
            raise web.HTTPConflict(text=str(error) if isinstance(error,ValueError) else 'Could not update build. Reopen Check Status.')
        finally:
            seat.building = False

    def pump(self,g):
        for seat,(session,_,_,expires) in list(self.drafts.items()):
            if not seat.pc or seat.session!=session or time.monotonic()>expires:
                del self.drafts[seat]
        for _ in range(2):
            try:seat,session,revision,keys,future=self.pending.get_nowait()
            except queue.Empty:break
            if not future.set_running_or_notify_cancel():continue
            try:
                with self.room.roster:
                    result=self.apply(g,seat,session,revision,keys)
                future.set_result(result)
            except Exception as error:
                print('Guest editor error',type(error).__name__,error)
                future.set_exception(error if isinstance(error,(OSError,ValueError)) else ValueError('Could not edit character'))
        editors = tuple(sorted(s.slot+1 for s in self.drafts))
        set_ed = getattr(self.room, 'set_editors', None)
        if set_ed: set_ed(editors)
        return editors

    def apply(self,g,seat,session,revision,keys):
        from online.players import starter
        from ex3ui.respec import Draft
        if self.room.phase not in MENUS or not seat.pc or not seat.choice or not seat.session or not isinstance(session,str) or not secrets.compare_digest(seat.session,session):
            raise ValueError('Wait for the next stage map.')
        choice=seat.choice
        path=choice.path(self.profiles.root)
        slot=seat.slot+1
        if not keys:
            self.profiles.import_pending(g,seat,choice)
            if slot in self.profiles.active:
                self.profiles.checkpoint(g)
            raw=self.profiles.load(g,path,choice) if path.exists() else starter(g,g['decoded'],choice)
            mapping=self.profiles.bindings(choice,path,raw)
            name=unicodedata.normalize('NFKC',raw[4:20].split(b'\0')[0].decode('cp932','ignore'))
            draft=Draft(raw,name,g['read'](0x2512614,100),mapping)
        else:
            entry=self.drafts.get(seat)
            if not entry or entry[:2]!=(session,revision):
                raise ValueError('Build expired. Reopen Check Status.')
            draft=entry[2]
            for key in keys:
                action=draft.input(key)
                if action:
                    if action=='save':
                        data=draft.encode()
                        g['u'].mem_write(g['decoded'],data)
                        self.profiles.store(g,choice,g['decoded'],data,draft.bindings)
                        if slot in self.profiles.active:
                            addr=g['call'](0x4562e0,slot)
                            g['u'].mem_write(addr,data)
                            self.profiles.last[slot]=data
                            if slot in self.profiles.runners:
                                self.profiles.runners[slot][1].map=dict(draft.bindings.map)
                        self.profiles.push_sync_save(seat,choice)
                        seat.notice='Saved'
                    del self.drafts[seat]
                    return dict(action=action),None
        revision=secrets.token_hex(12)
        self.drafts[seat]=(session,revision,draft,time.monotonic()+120)
        page='moves' if draft.moves else ('status','skills','confirm')[draft.page]
        return dict(page=page,revision=revision,points=draft.points,skills=draft.sp),draft.paint()
