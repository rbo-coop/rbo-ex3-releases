"""One-use WebSocket tickets and game stream for the online room."""
import asyncio, base64, json, secrets, socket, time
from aiohttp import web, WSMsgType

class Remote:
    connectionState='connecting'
    def __init__(self,codec='vp8'):
        self.ticket=secrets.token_urlsafe(24)
        self.ws=None
        self.codec='h264' if codec=='h264' else 'vp8'

    async def close(self):
        if self.ws:await self.ws.close()

    async def stream(self,seat,ws):
        self.ws=ws
        self.connectionState='connected'
        video=seat.room.video.subscribe(codec=self.codec)
        audio=seat.room.audio()
        is_h264=self.codec=='h264'
        async def media():
            while True:
                p=await video.recv()
                tag=(4 if p.is_keyframe else 3) if is_h264 else int(p.is_keyframe)
                await ws.send_bytes(bytes([tag])+bytes(p))
        async def sound():
            while True:
                f=await audio.recv()
                await ws.send_bytes(b'\x02'+bytes(f.planes[0])[:882])
        async def status():
            last=None
            last_room=None
            chat_seen=max(0,seat.room.chat_seq-10)
            save_seen=0
            while True:
                with seat.lock:
                    state=(seat.epoch,seat.pad.active,seat.pad.ack,seat.slot+1,seat.room.phase,seat.notice)
                    pong=seat.pending_pong
                    seat.pending_pong=None
                    sseq=getattr(seat,'save_seq',0)
                    sblob=getattr(seat,'pending_save_out',None) if sseq>save_seen else None
                if state!=last:
                    await ws.send_str(json.dumps(state))
                    last=state
                if pong is not None:
                    await ws.send_str(json.dumps({'pong':pong}))
                if sblob:
                    await ws.send_str(json.dumps({'save':base64.b64encode(sblob).decode('ascii')}))
                    save_seen=sseq
                snap=seat.room.room_snapshot()
                if snap!=last_room:
                    await ws.send_str(json.dumps({'room':snap}))
                    last_room=snap
                for seq,slot,name,text in seat.room.chat_since(chat_seen):
                    await ws.send_str(json.dumps({'chat':[slot,name,text]}))
                    chat_seen=seq
                await asyncio.sleep(.004)
        async def receive():
            async for m in ws:
                if seat.pc is not self:return
                if m.type==WSMsgType.TEXT and (seat.hotkey(m.data) or seat.chat(m.data) or seat.ping(m.data) or seat.quality(m.data) or seat.ready_flag(m.data)):continue
                with seat.lock:
                    if m.type==WSMsgType.BINARY:
                        if seat.pad.active:
                            seat.pad.receive(m.data,time.monotonic()*1000)
                            if not seat.pad.active:seat.reset()
                    elif m.data in ('ready','blur'):
                        seat.focus=m.data=='ready'
                        seat.reset()
                    else:return
        tasks=[asyncio.create_task(f()) for f in (receive,status,media,sound)]
        try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            video.stop()
            audio.stop()
            await seat.close(self)

async def socket(room,request):
    origins={f'http://{room.ip}:8765'}
    if room.alias:origins.add(f'http://{room.alias}:8765')
    if getattr(room,'port',None) and room.port!=8765:
        origins.add(f'http://{room.ip}:{room.port}')
    if room.internet:
        if not room.origin:raise web.HTTPForbidden()
        origins={room.origin}
    if request.headers.get('Origin') not in origins:raise web.HTTPForbidden()
    ticket=request.headers.get('Sec-WebSocket-Protocol','').encode()
    if not ticket:raise web.HTTPForbidden()
    for seat in room.seats:
        peer=seat.pc
        peer_ticket=getattr(peer,'ticket',None)
        if peer and isinstance(peer_ticket,str) and peer_ticket and secrets.compare_digest(peer_ticket.encode(),ticket):
            ws=web.WebSocketResponse(protocols=[peer_ticket],heartbeat=10,max_msg_size=2048)
            peer.ticket=None
            await ws.prepare(request)
            try:
                sock=request.transport.get_extra_info('socket') if request.transport else None
                if sock is not None:sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            except Exception:pass
            if seat.pc is peer:await peer.stream(seat,ws)
            return ws
    raise web.HTTPForbidden()
