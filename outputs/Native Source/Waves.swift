import Foundation
// EX3 enemy schedule, FUN_00425540 / FUN_00425950 / FUN_00425b30.
struct Spawn {
    let id:Int,group:Int,x:Int,y:Int,mode:Int,flags:Int,tag:Int,raw:[Int]
}
final class Wave {
    var cursor=0,loop=0,timer=0,repeats=0
    var options=[Int:Int]()
    func reset() {timer=0; repeats=0;options.removeAll()}
}
extension ScriptVM {
    func tickWaves() throws {
        for channel in 0..<4 where switches[channel,default:0] != 0 {
            guard let w=waves[channel] else {throw Fault.missing("wave \(channel)")}
            if w.timer>0 {w.timer-=1}
            try advance(w, channel)
        }
    }
    private func advance(_ w:Wave,_ channel:Int)throws {
        func at(_ i:Int)throws->Int {try read(w.cursor+4*i)}
        func skip(_ n:Int){w.cursor+=4*n}
        for _ in 0..<4096 {
            let code=try at(0)
            switch code {
            case -1:switches[channel]=0;skip(1);return
            case 0,5,13,20:
                if (code==0 || code==5) && active.filter({$0.group==1}).count>=32 {return}
                var pos=w.cursor+4
                if code==5 {
                    let n=try at(1),r=try random(at(2))
                    guard n>0 && n<=4096 else {throw Fault.bounds(n)}
                    pos=w.cursor+12
                    for _ in 0..<n {if try read(pos)>r {break};pos+=52}
                    pos+=4;skip(3+n*13)
                }else{skip(13)}
                let rec=try (0..<12).map{try read(pos+4*$0)}
                if rec[1] != -1 {
                    let delta=try random(rec[6]-rec[5]+1)
                    var x=rec[7]+rec[5]+delta
                    if rec[4]&3==1 {x+=leftEdge;if rec[4]&0x10000000 != 0 {x=max(leftEdge,x)}}
                    if rec[4]&3==2 {x+=rightEdge;if rec[4]&0x10000000 != 0 {x=min(rightEdge,x)}}
                    if rec[10]==0 {_=try random(2)}
                    let spawn=Spawn(id:rec[1],group:code==13 ? 2:(code==20 ? 5:1),x:x,y:rec[8],mode:w.options[3] ?? rec[9],flags:rec[11],tag:w.options[2,default:0],raw:rec)
                    active.append(spawn);spawns.append(spawn)
                }
                if rec[11]&255==1 {switches[channel]=0;return}
            case 1:if playerX < (try at(2)){return};skip(3)
            case 2:if active.filter({$0.group==1}).count > (try at(1)){return};skip(2)
            case 3:w.timer=try at(1);skip(2)
            case 4:if w.timer > (try at(1)){return};skip(2)
            case 6:skip(1);w.loop=w.cursor
            case 7:w.cursor=w.loop
            case 8,18:
                let id=try at(1)
                if active.contains(where:{$0.group==1 && (code==8 ? $0.id:$0.tag)==id}){return}
                skip(2)
            case 9:let i=try at(1);switches[i]=try at(2);skip(3)
            case 10:w.repeats=try at(1);skip(2)
            case 11,12:w.repeats-=1;if w.repeats<1 {skip(1)}else {w.cursor=w.loop;if code==11{return}}
            case 14:
                let n=try at(1);guard (0...1024).contains(n) else {throw Fault.bounds(n)}
                let ids=try (0..<n).map{try at(2+$0)}
                if active.contains(where:{$0.group==1 && ids.contains($0.id)}) {return};skip(n+2)
            case 15:if active.contains(where:{$0.group==1}){return};skip(1)
            case 16:
                let k=try at(1),v=try at(2)
                if k==3 && v != 0 {
                    let n=try at(3),roll=try random(at(4))
                    guard (1...4096).contains(n) else {throw Fault.bounds(n)}
                    for j in 0..<n where try at(5+j*2)>roll {w.options[k]=try at(6+j*2);break}
                    skip(5+n*2)
                }else {w.options[k]=k==3 ? nil:v;skip(k==0 || k==4 ? 4:3)}
            case 17:w.reset();skip(1)
            case 19:events.append((20,8,[try at(1)]));skip(2)
            default:throw Fault.unsupported(w.cursor,-1,code)
            }
        }
        throw Fault.limit
    }
}
extension ScriptVM {
 func waveOffsets()->[(Int,Int)] {
  var offsets=[(Int,Int)]()
  for i in stride(from:48,to:memory.count-4,by:2) where memory[i]==13 && memory.int(i)==13 && memory.int(i-4)==2 {
   let long=memory.int(i-12)==11
   let p=memory.int(i-(long ? 26:12))
   let channel=memory.int(i-(long ? 42:28))
   if p>0 && p<memory.count-4 && (0...3).contains(channel) && !offsets.contains(where:{$0.0==p}) {offsets.append((p,channel))}
  }
  return offsets
 }
 func sample(_ offset:Int)->[Spawn] {
  let sim=ScriptVM(module),w=Wave();sim.waves[0]=w;w.cursor=offset;sim.switches[0]=1
  sim.playerX=100000;sim.rightEdge=960
  for _ in 0..<100 {
   do{try sim.tickWaves()}catch{break}
   if sim.switches[0]==0 || sim.spawns.count>=48 {break}
   w.timer=0;sim.active=[]
  }
  return sim.spawns.filter{$0.group==1}
 }
}
