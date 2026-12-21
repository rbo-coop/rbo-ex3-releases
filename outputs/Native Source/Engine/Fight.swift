import AppKit

let stageNames=["Prontera","Morroc","Payon Cave","Orc Village","Izlude","Geffen","North Prontera","Terror","Bot Arena","Underground","Sunken Ship","Toy Factory","Pyramid","Sphinx","Amatsu"]
let bindings:[[UInt16]]=[[123,124,49,6,7,8],[0,2,13,3,5,4],[38,37,34,16,32,35]]
let classSkills=["Bash","Double Strafe","Fire Bolt","Heal","Mammonite","Sonic Blow","First Aid"]
let palette:[NSColor]=[gold,.systemTeal,.systemPink]
let testing=CommandLine.arguments.contains("--test")
final class Sound {
    var track:NSSound?,effects=[String:NSSound](),enabled=true
    func loop(_ name:String?) {
        track?.stop();track=nil
        guard !testing,let name=name,let bytes=try? assets.data(name) else{return}
        track=NSSound(data:bytes);track?.loops=true;track?.volume=0.22
        if enabled {track?.play()}
    }
    func toggle(){enabled.toggle();if enabled {if track?.resume() != true {track?.play()}}else{track?.pause()}}
    func effect(_ key:String){
        if testing{return}
        if effects[key]==nil,let bytes=try? assets.data(key+".WAV"){effects[key]=NSSound(data:bytes)}
        effects[key]?.stop();effects[key]?.volume=0.4;effects[key]?.play()
    }
}
let sound=Sound()
final class Fighter {
    let role:Int,actor:Actor,index:Int
    var x:Double,y=0.0,vy=0.0,facing=1.0
    var hp=100,mp=80,timer=0,action=0,hurt=0,attack=0,skill=0,frame=0
    var level:Int,experience:Int
    var kind:Int {role/2}
    var ranged:Bool {kind==1 || kind==2}
    init(_ r:Int,_ i:Int,_ stats:Int){
        role=r;index=i;actor=Actor(roles[r],128)!
        x=250-Double(i)*76;experience=stats;level=min(99,1+experience/15)
    }
    func animate(_ a:Int){if a != action {action=a;frame=0}}
    func update(_ keys:Set<UInt16>,_ fight:Fight){
        if hp<=0{return}
        let k=bindings[index]
        let dx=(keys.contains(k[1]) ? 1.0:0)-(keys.contains(k[0]) ? 1.0:0)
        hurt=max(0,hurt-1);timer=max(0,timer-1);frame+=1;skill=max(0,skill-1)
        if fight.clock%14==0 {mp=min(100,mp+1)}
        if dx != 0 && timer==0 && hurt<37 {facing=dx;x+=dx*5.7}
        if keys.contains(k[2]) && y==0 && hurt<37 {vy=16}
        y=max(0,y+vy);vy-=0.78
        if timer==0 && hurt<37 {
            let special=keys.contains(k[5]) && mp>=25 && skill==0
            if special || keys.contains(k[3]) || keys.contains(k[4]){
                attack=special ? 3:(keys.contains(k[4]) ? 2:1)
                if special {mp-=25;skill=50}
                animate(attack);frame=0;timer=[0,22,33,42][attack]
            }else{animate(y>0 ? (vy>0 ? 12:14):(dx==0 ? 0:11))}
        }
        let hits=[[13],[10,19],[9,18,27],[13],[15],[7,11,15,19,23,27],[13]]
        if timer>0 && (attack==3 ? hits[kind].contains(frame):frame==[0,6,12][attack]) {
            let power=attack==3 ? [10,6,5,0,14,3,0][kind]+level/4:[0,2,4][attack]+level/4
            if attack==3 && frame==hits[kind][0] {fight.burst(x,270-y,classSkills[kind],.cyan)}
            if attack==3 && (kind==3 || kind==6) {
                for p in fight.party where p.hp>0 && (kind==3 || p===self) {p.hp=min(100,p.hp+30)}
                fight.burst(x,340,"+30",.systemGreen);return
            }
            let range:Double=attack==3 ? (ranged ? 730:330):(ranged ? 570:(attack==1 ? 166:212))
            fight.swings.append(Swing(x:x,y:365-y,dir:facing,reach:range,t:10,color:attack==3 ? .cyan:palette[index]))
            for m in fight.enemies where m.hp>0 && m.targetable {
                let d=(m.x-x)*facing
                guard d > -64 && d<range && abs(m.y-y)<130 else{continue}
                m.hp-=power;m.stun=attack==3 && kind==0 ? 44:16
                let push:Double=attack==3 && kind==4 ? 95:(kind==5 && attack==3 ? 2:27)
                m.x=min(fight.end,max(fight.camera+40,m.x+facing*(m.boss ? 6:push)))
                fight.burst(m.x,357-m.y,"\(power)",attack==3 ? .cyan:gold);sound.effect(attack==1 ? "HIT01":"HIT03")
                if m.hp<=0 {fight.kills+=1;if fight.kills%8==0 {for member in fight.party where member.hp>0 {member.hp=min(100,member.hp+12)}};experience+=m.boss ? 5:1;level=min(99,1+experience/15);mp=min(100,mp+5)}
            }
        }
        if hurt>36 {animate(23)}
    }
}
struct Popup {var x,y:Double;var text:String;var color:NSColor;var time=34}
struct Swing {var x,y,dir,reach:Double;var t:Int;var color:NSColor}
final class Enemy {
    let spawn:Spawn,actor:Actor?,key:String,boss:Bool,maximum:Int
    var targetable:Bool {spawn.group==1 && !key.contains("NPC") && key != "KAFRA"}
    var hp:Int,x:Double,y:Double,age=0,stun=0,facing = -1.0,action=0
    init(_ s:Spawn,_ model:Actor?,_ name:String,_ level:Int){
        key=name;actor=model;spawn=s;x=Double(s.x);y=Double(-s.y)
        boss=["EQURIPS","MAYA","WOLYAFA","DEVIOUS","DOPPELGANGER","GOLDENBUG","STORMKNIGHT","SAMURAI","BAPHOMET","DOPPEL","DRAKE","OSIRIS","PHARAOH","GOLDEN_BUG","ORC_HERO","GARM","DARKLORD"].contains(name)
        maximum=boss ? 55+level*2:4+level/3;hp=maximum
    }
    func update(_ f:Fight){
        age+=1
        guard targetable,let p=f.party.filter({$0.hp>0}).min(by:{abs($0.x-x)<abs($1.x-x)}) else{return}
        if stun>0 {stun-=1;action=23;return}
        let dist=p.x-x
        facing=dist>0 ? 1:-1
        if abs(dist)>1250 {x+=facing*6;return}
        y=abs(dist)<700 ? max(0,sin(Double(age%96)*0.085))*48:0
        if boss && age%180==125 {f.burst(x,275-y,"!",.systemRed)}
        if boss && age%180==154 {
            f.swings.append(Swing(x:x,y:420,dir:facing,reach:350,t:10,color:.systemRed))
            for hero in f.party where hero.hp>0 && hero.hurt==0 && abs(hero.x-x)<350 && hero.y<60 {
                hero.hp=max(0,hero.hp-8);hero.hurt=42;f.burst(hero.x,300,"−8",.systemRed)
            }
        }
        if abs(dist)>76 {x+=facing*(boss ? 2.2:1.5);action=10}
        else {
            action=1
            if p.hurt==0 && abs(p.y-y)<84 && age%36<10 {
                let damage=boss ? 15:6;p.hp=max(0,p.hp-damage);p.hurt=48;p.x+=facing*30
                f.burst(p.x,310-p.y,"−\(damage)",.systemRed)
            }
        }
    }
}
final class Fight {
    var stage:Int,vm:ScriptVM,scene=Scene(),party=[Fighter](),enemies=[Enemy](),popups=[Popup](),swings=[Swing]()
    var models=[Int:Actor](),names=[Int:String]()
    var camera=0.0,clock=0,kills=0,state=0,errorMessage="",started=false
    var end:Double {max(1120,scene.width-150)}
    init(_ id:Int,_ players:[Int],_ xp:[Int])throws{
        stage=id;vm=try assets.stage(id)
        for (i,role) in players.enumerated(){party.append(Fighter(role,i,xp[role]))}
        _=try vm.roster();try vm.run("StageInit");scene.process(vm)
        for _ in 0..<8 {try vm.run("StageMainCallback");try vm.tickWaves();scene.process(vm)}
        var bosses=[Spawn]()
        let final=["EQURIPS","MAYA","WOLYAFA","ORC_HERO","DEVIOUS","DOPPELGANGER","BAPHOMET","BAPHOMET","PEKOKNIGHT","GOLDENBUG","DRAKE","STORMKNIGHT","OSIRIS","PHARAOH","SAMURAI"][id-1]
        for (offset,_) in vm.waveOffsets() {
            var pack=[Spawn]()
            for spawn in vm.sample(offset) {
                let key=names[spawn.id] ?? nameFor(spawn.id)
                names[spawn.id]=key
                if key==final {if bosses.isEmpty {bosses.append(spawn)};continue}
                if key.contains("NPC") || key.contains("_OBJ") || ["KAFRA","ORC_FENCE","ORC_WASHING","PYRAMID_TRAP"].contains(key) {continue}
                if pack.count<8 {pack.append(spawn)}
            }
            if !pack.isEmpty {encounters.append(pack)}
        }
        if !bosses.isEmpty {encounters.append(bosses)}
        if encounters.isEmpty {throw ScriptVM.Fault.missing("stage encounters")}
        sound.loop(scene.sounds[5]?[1] ?? scene.sounds[5]?[0])
    }
    func burst(_ x:Double,_ y:Double,_ text:String,_ color:NSColor){popups.append(Popup(x:x,y:y,text:text,color:color))}
    var encounters=[[Spawn]](),wave=0,delay=0
    func encounter(){
        if !enemies.isEmpty {return}
        if delay>0 {delay-=1;return}
        guard wave<encounters.count else{return}
        let lead=party.filter{$0.hp>0}.map{$0.x}.max() ?? 0
        let trigger=300+(end-600)*Double(wave)/Double(max(1,encounters.count-1))
        if lead<trigger {return}
        for (i,s) in encounters[wave].enumerated(){
            let key=names[s.id]!
            if models[s.id]==nil {models[s.id]=Actor(key,64)}
            let enemy=Enemy(s,models[s.id],key,stage)
            if testing && (enemy.actor?.frames.contains(where:{!$0.isEmpty}) != true) {print("missing",stage,key)}
            enemy.x=min(end,lead+370+Double(i)*83)
            enemy.y=0
            enemies.append(enemy)
        }
        wave+=1;delay=42;started=true
    }
    func step(_ keys:Set<UInt16>){
        if state != 0 {return}
        clock+=1
        encounter()
        let limit=enemies.map{$0.x+110}.min() ?? end
        for p in party {p.update(keys,self);p.x=min(end,max(camera+50,min(limit,p.x)))}
        for m in enemies where m.hp>0 {m.update(self)}
        enemies.removeAll{$0.hp<=0 || (!$0.targetable && $0.age>600 && $0.x<camera-200)}
        for i in popups.indices {popups[i].time-=1;popups[i].y-=1.3};popups.removeAll{$0.time<=0}
        for i in swings.indices {swings[i].t-=1};swings.removeAll{$0.t<=0}
        let living=party.filter{$0.hp>0}
        if living.isEmpty {state=2;return}
        let lead=living.map{$0.x}.max()!
        camera=max(0,min(scene.width-960,lead-365,(enemies.map{$0.x}.min() ?? lead)-65))
        for p in living {p.x=max(p.x,camera+50)}
        if lead>=end-1 && wave==encounters.count && started && !enemies.contains(where:{$0.targetable}) {state=3}
    }
}
