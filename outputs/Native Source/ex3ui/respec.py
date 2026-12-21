"""Edit a copy of the selected EX3 save. Only allocation fields are mutable."""
import struct
from . import data, hotkeys, skills, status, guide, creation


class Draft:
    def __init__(self, raw, name, costs, mapping, job_override=None):
        self.raw = raw
        self.job = job_override if job_override is not None else struct.unpack_from('<I', raw)[0]
        self.name = name
        self.costs = costs
        self.values = list(struct.unpack_from('<6I', raw, 0x20))
        self.points = struct.unpack_from('<I', raw, 0x38)[0]
        self.bonus = tuple(struct.unpack_from('<6I', raw, 0x3c))
        self.sp = struct.unpack_from('<I', raw, 0x504)[0]
        self.levels = {s: struct.unpack_from('<I', raw, 0x54+4*s)[0]
                       for s in data.class_skills(self.job)}
        self.bindings = hotkeys.Bindings(mapping)
        self.focus = 0
        self.sid = skills.layout(self.job)[1][0]
        self.page = 0
        self.moves = False
        self.move_scroll = 0
        self.move_show_all = False
        self.notice = ''

    def encode(self):
        buf = bytearray(self.raw)
        struct.pack_into('<7I', buf, 0x20, *self.values, self.points)
        struct.pack_into('<I', buf, 0x504, self.sp)
        for sid, level in self.levels.items():
            struct.pack_into('<I', buf, 0x54+4*sid, level)
        return bytes(buf)

    def stat(self, delta):
        old = self.values[self.focus]
        index = min(old, old+delta)
        if not 1 <= index < len(self.costs):
            return
        cost = self.costs[index]
        if not 0 < cost < 9999 or delta*cost > self.points:
            return
        self.points -= delta*cost
        self.values[self.focus] += delta

    def available(self, sid):
        return all(self.levels[parent] >= need for parent,need in data.requirements(self.job,sid))

    def skill(self, delta):
        sid = self.sid
        if delta > 0:
            if self.sp and self.available(sid) and self.levels[sid] < data.max_level(self.job,sid):
                self.sp -= 1
                self.levels[sid] += 1
            return
        if not self.levels[sid]:
            return
        self.levels[sid] -= 1
        self.sp += 1
        # Only refund descendants whose prerequisite just stopped being met.
        changed = [sid]
        extra = 0
        while changed:
            parent = changed.pop()
            for child, rank in self.levels.items():
                if rank and any(p == parent and self.levels[p] < n
                                for p,n in data.requirements(self.job,child)):
                    extra += rank
                    self.levels[child] = 0
                    changed.append(child)
        self.sp += extra
        if extra:
            self.notice = f'Also refunded {extra} dependent skill pts'
        self.bindings.map = {b:s for b,s in self.bindings.map.items() if self.levels.get(s)}

    def input(self, pressed):
        self.notice = ''
        if self.moves:
            if pressed & (128|32|65536):
                self.moves = False
            elif pressed & 64:
                self.move_show_all = not self.move_show_all
                self.move_scroll = 0
            elif pressed & 4:
                self.move_scroll = max(0, self.move_scroll - 1)
            elif pressed & 8:
                self.move_scroll += 1
        elif pressed & 65536:
            return 'cancel'
        elif pressed & 32:
            if not self.page:
                return 'cancel'
            self.page -= 1
        elif pressed & 16:
            if self.page == 2:
                return 'save'
            self.page += 1
        elif pressed & 128 and self.page < 2:
            self.moves = True
            self.move_scroll = 0
            self.move_show_all = False
        elif self.page == 0:
            if pressed & 3:
                self.focus = (self.focus + (1 if pressed&1 else -1)) % 6
            elif pressed & 12:
                self.stat(1 if pressed&4 else -1)
        elif self.page == 1:
            if pressed & 3:
                self.sid = skills.navigate(self.job,self.sid,1 if pressed&1 else -1)
            elif pressed & 12:
                self.skill(1 if pressed&4 else -1)
            for _,bit in hotkeys.KEYS:
                if pressed & bit and self.levels[self.sid] and data.bindable(self.sid, self.job):
                    self.bindings.toggle(bit,self.sid)

    def paint(self, strict=False):
        view = status.StatusView(self.job,self.name,self.values,self.points,self.focus,self.levels,self.bonus)
        if self.moves:
            return guide.paint(view,self.page+1,strict,editing=True,scroll=self.move_scroll,show_all=self.move_show_all)
        if self.page == 0:
            return status.paint(view,strict,editing=True)
        if self.page == 1:
            sv = skills.SkillView(self.job,self.name,self.levels,{},self.sid,self.sp,self.bindings)
            return skills.paint(sv,strict,editing=True,notice=self.notice)
        return creation.paint_confirm(self.job,self.name,self.values,self.levels,self.bindings,strict,editing=True,bonus=self.bonus)
