"""EX3 guest profiles. Only the game thread reads or writes character files."""
from dataclasses import dataclass
import json, unicodedata, hashlib, os, re, struct, tempfile
from pathlib import Path

# Starting rows confirmed on EX3's skill page, in job-pair order.
FIRST_SKILLS=((5,7),(12,14),(20,21),(35,36),(54,56),(43,48))

@dataclass(frozen=True)
class Choice:
    owner:str
    job:int
    name:str
    slot:int=1
    build:tuple=()

    @classmethod
    def parse(cls,fields):
        owner,job,name=fields.get('owner'),fields.get('job'),fields.get('name')
        if not isinstance(owner,str) or not re.fullmatch('[0-9a-f]{48}',owner):
            raise ValueError('Invalid browser profile')
        if type(job)!=int or not 2<=job<=17:raise ValueError('Choose a class')
        if not isinstance(name,str) or not re.fullmatch('[A-Za-z0-9]{1,7}',name):
            raise ValueError('Use 1–7 letters or numbers for your name')
        slot=fields.get('slot',1)
        if type(slot)!=int or slot not in (1,2,3):raise ValueError('Choose a save slot')
        build=()
        if 'build' in fields:
            from online.select_ui import validate
            build=validate(job,fields['build'])
        return cls(hashlib.sha256(owner.encode()).hexdigest(),job,name,slot,build)

    def path(self,root):
        suffix='' if self.slot==1 else f'-s{self.slot}'
        target=(root/self.owner/f'class-{self.job}{suffix}.sv4').resolve()
        if not target.is_relative_to(root.resolve()):
            raise ValueError('Invalid save path')
        return target

def starter(g,addr,choice):
    # Initialize a character record, never an actor or a pointer.
    mem=g['u']
    mem.mem_write(addr,bytes(0x660))
    g['call'](0x456210,addr)
    from online.select_ui import cost, data as _ui_data
    eng_job=_ui_data.engine_job(choice.job)
    g['put'](addr,eng_job)
    name=''.join(chr(ord(v)+0xfee0) for v in choice.name).encode('cp932')
    mem.mem_write(addr+4,name+b'\0')
    stats,ids,_=choice.build or ((10,10,9,9,9,9),FIRST_SKILLS[(eng_job-2)//2],())
    if choice.name.strip().lower()=='sword':
        sg=sum(g['signed32'](g['read'](0x250bbd8+lv*4)[0]) for lv in range(2,41))
        sk=sum(g['signed32'](g['read'](0x2512398+lv*4)[0]) for lv in range(2,41))
        g['put'](addr+0x18,40)
        g['put'](addr+0x1c,40)
        g['put'](addr+0x20,*stats,max(0,100+sg-cost(stats)))
        for skill in set(ids):
            g['put'](addr+0x54+4*skill,ids.count(skill))
        g['put'](addr+0x504,max(0,2+sk-len(ids)))
        g['put'](addr+0x508,1350000)
        g['put'](addr+0x50c,1350000)
        jb_base=0x250be34+((eng_job//2)*101+40)*24
        mem.mem_write(addr+0x3c,bytes(mem.mem_read(jb_base,24)))
    else:
        g['put'](addr+0x20,*stats,100-cost(stats))
        for skill in set(ids):
            g['put'](addr+0x54+4*skill,ids.count(skill))
        g['put'](addr+0x504,2-len(ids))
    return bytes(mem.mem_read(addr,0x660))

class Profiles:
    def __init__(self,room,test=False):
        self.room=room
        self.temp=tempfile.TemporaryDirectory() if test else None
        _work=Path(os.getenv('EX3_WORK_DIR','').strip()) if os.getenv('EX3_WORK_DIR','').strip() else Path('work')
        self.root=Path(self.temp.name) if test else (_work/'lan'/'guests')
        room.guest_root=self.root
        from online.builds import Builds
        self.builds=room.builds=Builds(self)
        self.active={}
        self.runners={}
        self.last={}

    def load(self,g,path,choice):
        blob=path.read_bytes()
        if len(blob)!=0x66c:raise ValueError('guest save length')
        if path!=g['scratch']:g['scratch'].write_bytes(blob)
        from online.select_ui import data as _ui_data
        if g['call'](0x456a90,29,g['decoded'])!=1 or g['read'](g['decoded'])[0]!=_ui_data.engine_job(choice.job):
            raise ValueError('guest save failed EX3 validation')
        return bytes(g['u'].mem_read(g['decoded'],0x660))

    def bindings(self,choice,path,data):
        from online.select_ui import hotkeys
        keys=choice.build[2] if choice.build else ()
        if path.exists():
            try:keys=json.loads(path.with_suffix('.info').read_text()).get('keys',[])
            except (ValueError,OSError):keys=[]
        mapping={bit:s for (_,bit),s in zip(hotkeys.KEYS,keys) if s and struct.unpack_from('<I',data,0x54+4*s)[0]}
        return mapping

    def import_pending(self,g,seat,choice):
        uploaded=getattr(seat,'pending_save',None)
        if uploaded is None:return None
        seat.pending_save=None
        if not (isinstance(uploaded,bytes) and len(uploaded)==0x66c):return None
        path=choice.path(self.root)
        try:
            g['scratch'].write_bytes(uploaded)
            data=self.load(g,g['scratch'],choice)
            if not path.parent.exists():
                self.root.mkdir(parents=True,exist_ok=True)
                if sum(1 for p in self.root.iterdir() if p.is_dir())<64:
                    path.parent.mkdir(mode=0o700,exist_ok=True)
            if path.parent.exists():
                tmp_u=None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
                        tmp_u=Path(out.name)
                        out.write(uploaded)
                        out.flush()
                    os.replace(tmp_u,path)
                finally:
                    if tmp_u:tmp_u.unlink(missing_ok=True)
                name=unicodedata.normalize('NFKC',data[4:20].split(b'\0')[0].decode('cp932','ignore'))
                lv,=struct.unpack_from('<I',data,0x18)
                pts,=struct.unpack_from('<I',data,0x38)
                sp,=struct.unpack_from('<I',data,0x504)
                summary=dict(name=name[:7],level=lv,stats=struct.unpack_from('<6I',data,0x20),keys=[])
                info_tmp=None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w',encoding='utf-8') as out:
                        info_tmp=Path(out.name)
                        json.dump(summary,out)
                        out.flush()
                    os.replace(info_tmp,path.with_suffix('.info'))
                finally:
                    if info_tmp:info_tmp.unlink(missing_ok=True)
                seat.stats=(lv,pts,sp)
                seat.notice=f'Loaded {name[:7]} Lv.{lv}'
            print('LAN imported uploaded save',seat.slot+2,choice.job)
            return data
        except (OSError,ValueError) as uerr:
            print('Guest uploaded save rejected',uerr)
            return None

    def push_sync_save(self,seat,choice):
        try:
            sv4=choice.path(self.root).read_bytes()
            if len(sv4)==0x66c:
                with seat.lock:
                    seat.pending_save_out=sv4
                    seat.save_seq=getattr(seat,'save_seq',0)+1
        except OSError:pass

    def begin(self,g):
        from online.select_ui import hotkeys
        self.active.clear()
        self.runners.clear()
        self.last.clear()
        choices=self.room.freeze()
        jobs=g['guest_jobs']
        self.before=jobs.copy()
        if choices[1] and not choices[0] and jobs[0] is None:
            jobs[0]=g['job']  # EX3 requires contiguous party slots.
        for i,choice in enumerate(choices):
            if choice is None:continue
            path=choice.path(self.root)
            try:
                seat=self.room.seats[i]
                data=self.import_pending(g,seat,choice)
                if data is None:
                    if path.exists():
                        data=self.load(g,path,choice)
                        print('LAN restored',i+2,choice.job)
                    else:
                        data=starter(g,g['decoded'],choice)
                mapping=self.bindings(choice,path,data)
                self.runners[i+1]=(hotkeys.MacroPlayer(),hotkeys.Bindings(mapping))
                if self.temp and choice.build and not path.exists():
                    stats,skills,_=choice.build
                    assert struct.unpack_from('<6I',data,0x20)==stats
                    assert all(struct.unpack_from('<I',data,0x54+s*4)[0]==skills.count(s) for s in set(skills))
                    print('PASS custom EX3 record',choice.slot,stats,skills)
                self.active[i+1]=(choice,data)
                jobs[i]=choice.job
                if i and jobs[0] is None:jobs[0]=g['job']
            except (OSError,ValueError) as error:
                print('Guest load failed',error)
                self.room.seats[i].notice='Save unreadable · temporary copy'
                jobs[i]=g['job']

    def pad(self,slot,bits,read,mem):
        if slot not in self.active:return bits
        runner,binds=self.runners[slot]
        seat=self.room.seats[slot-1]
        with seat.lock:
            button,seat.shortcut=seat.shortcut,0
            if not seat.pad.active:
                runner.reset()
                return bits
        if not (button or runner.busy or runner.previous):return bits
        hero=read(0xadff5c+slot*4)[0]
        left=bool(hero and mem.mem_read(hero+0x54c,1)[0])
        result=runner.feed(bits|button,binds,self.active[slot][0].job,left)
        if self.temp and button:print('Guest macro',slot+1,runner.fired[-1:])
        return result

    def end(self,jobs):
        jobs[:]=self.before
        self.active.clear()

    def store(self,g,choice,addr,data,bindings):
        path=choice.path(self.root)
        temp=None
        try:
            from online.select_ui import data as _ui_data
            if g['read'](addr)[0]!=_ui_data.engine_job(choice.job) or g['call'](0x456b00,29,addr)!=1:
                raise ValueError('unexpected EX3 guest record')
            if self.load(g,g['scratch'],choice)!=data:raise ValueError('record round trip')
            if not path.parent.exists():
                self.root.mkdir(parents=True,exist_ok=True)
                if sum(1 for p in self.root.iterdir() if p.is_dir())>=64:
                    raise OSError('guest save limit reached')
                path.parent.mkdir(mode=0o700,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
                temp=Path(out.name)
                out.write(g['scratch'].read_bytes())
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp,path)
            name=unicodedata.normalize('NFKC',data[4:20].split(b'\0')[0].decode('cp932','ignore'))
            keys=[sid or 0 for _,_,sid in bindings.items()]
            summary=dict(name=name[:7],level=struct.unpack_from('<I',data,0x18)[0],
                         stats=struct.unpack_from('<6I',data,0x20),keys=keys)
            info_tmp=None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w',encoding='utf-8') as out:
                    info_tmp=Path(out.name)
                    json.dump(summary,out)
                    out.flush()
                os.replace(info_tmp,path.with_suffix('.info'))
            finally:
                if info_tmp:info_tmp.unlink(missing_ok=True)
        finally:
            if temp:temp.unlink(missing_ok=True)

    def checkpoint(self,g):
        for slot,(choice,_) in self.active.items():
            addr=g['call'](0x4562e0,slot)
            data=bytes(g['u'].mem_read(addr,0x660))
            if self.last.get(slot)==data:continue
            try:
                self.store(g,choice,addr,data,self.runners[slot][1])
                self.last[slot]=data
                seat=self.room.seats[slot-1]
                self.push_sync_save(seat,choice)
                seat.notice='Saved'
                import struct as _st
                lv,=_st.unpack_from('<I',data,0x18)
                pts,=_st.unpack_from('<I',data,0x38)
                sp,=_st.unpack_from('<I',data,0x504)
                prev_lv=getattr(seat,'stats',(1,0,0))[0]
                seat.stats=(lv,pts,sp)
                if lv>prev_lv and hasattr(self.room,'post_chat'):
                    self.room.post_chat(0,'',f'{choice.name} reached Lv.{lv}!')
                if pts>0 or sp>0:seat.lobby_ready=False
                print('LAN saved',slot+1,choice.job)
            except (OSError,ValueError) as error:
                self.room.seats[slot-1].notice='Save failed · check Mac'
                print('Guest save failed',error)
