import AppKit
let logo=img("TITLE").cropping(to:R(x:0,y:0,width:520,height:175))!
func logoImage(_ c:CGContext){draw(c,logo,R(x:26,y:10,width:390,height:131))}
final class Game:NSView {
 override var acceptsFirstResponder:Bool {true}
 override var isFlipped:Bool {true}
 var keys=Set<UInt16>(),players=[0],slot=0,id=1,time=0,problem=""
 var fight:Fight?,preview=Scene(),heroes=[Actor]()
 var xp=Array(repeating:0,count:14),cleared=Set<Int>()
 let defaults=UserDefaults(suiteName:"local.rbo.ex3native.progress")!
 func refresh(){
  heroes=players.compactMap{Actor(roles[$0],8)}
  preview=Scene()
  do {
   let vm=try assets.stage(id);_=try vm.roster();try vm.run("StageInit");preview.process(vm)
   for _ in 0..<8 {try vm.run("StageMainCallback");try vm.tickWaves();preview.process(vm)}
   problem=""
  }catch{problem=String(describing:error)}
 }
 func setup(){
  if let a=defaults.array(forKey:"experience") as? [Int],a.count==14 {xp=a}
  cleared=Set(defaults.array(forKey:"cleared") as? [Int] ?? [])
  refresh()
 }
 func start(){
  _=Timer.scheduledTimer(withTimeInterval:1.0/60,repeats:true){[weak self] _ in
   guard let g=self else{return}
   if g.window?.isKeyWindow != true {g.keys.removeAll();if g.fight?.state==0 {g.fight?.state=1}}
   g.tick()
  }
 }
 func tick(){
  time+=1
  if let f=fight,f.state==0 {
   f.step(keys)
   if f.state==3 {
    for p in f.party {xp[p.role]=max(xp[p.role],p.experience)}
    cleared.insert(id);defaults.set(xp,forKey:"experience");defaults.set(Array(cleared),forKey:"cleared")
   }
  }
  needsDisplay=true
 }
 func play(){
  keys.removeAll();fight=nil
  do {fight=try Fight(id,players,xp)}catch{problem=String(describing:error)}
 }
 override func keyUp(with e:NSEvent){keys.remove(e.keyCode)}
 override func keyDown(with e:NSEvent){
  if !e.isARepeat {press(e.keyCode)}
 }
 func press(_ k:UInt16){
  if k==46 {sound.toggle();return}
  if let f=fight {
   if k==53 {
    keys.removeAll()
    if f.state==0 {f.state=1}
    else {sound.loop(nil);fight=nil;refresh()}
   }else if k==36 {
    if f.state==1 {f.state=0}
    else if f.state>1 {if f.state==3 {id=id%15+1};play()}
   }else if f.state==0 {keys.insert(k)}
   return
  }
  switch k {
  case 36:play();return
  case 123,124:players[slot]=(players[slot]+(k==124 ? 1:13))%14
  case 125,126:id=(id+(k==125 ? 1:14)-1)%15+1
  case 48:slot=(slot+1)%players.count;return
  case 18,19,20:
   let count=Int(k)-17
   while players.count<count {players.append(players.count*2)}
   players=Array(players.prefix(count));slot=count-1
  default:return
  }
  refresh()
 }
 override func draw(_ dirtyRect:NSRect){
  let c=NSGraphicsContext.current!.cgContext
  c.saveGState();defer{c.restoreGState()}
  c.scaleBy(x:bounds.width/960,y:bounds.height/540)
  guard let f=fight else {
   preview.paint(c,0);logoImage(c)
   rect(c,R(x:548,y:36,width:380,height:105),ink,14)
   text("↑ ↓    STAGE   \(id) / 15    "+(cleared.contains(id) ? "✓":""),572,52,16,gold)
   text(stageNames[id-1],572,78,31)
   for (i,a) in heroes.enumerated(){
    let x=480+Double(i)*296-Double(players.count-1)*148
    let color=i==slot ? gold:.white
    a.paint(c,a.pose(0,time),x,344,1.38,1)
    rect(c,R(x:x-141,y:348,width:282,height:82),ink,12)
    text("P\(i+1)   ‹  \(roles[players[i]].replacingOccurrences(of:"_",with:" "))  ›",x,359,21,color,true)
    text(["← →   Space   Z X C","A D   W   F G H","J L   I   Y U P"][i],x,393,16,.white,true)
   }
   rect(c,R(x:0,y:452,width:960,height:88),ink,0)
   text("1–3   Party size      Tab   Player      ← →   Character",32,469,17)
   text(problem.isEmpty ? "Move   /   Jump   /   Light, Heavy, Skill      •      M   Music":problem,32,501,14,.lightGray)
   rect(c,R(x:688,y:469,width:240,height:54),gold,12);text("Return    Play  ›",808,483,20,ink,true)
   return
  }
  f.scene.paint(c,f.camera)
  c.saveGState();c.translateBy(x:-f.camera,y:0)
  func shadow(_ x:Double){
   c.setFillColor(NSColor.black.withAlphaComponent(0.25).cgColor);c.fillEllipse(in:R(x:x-40,y:443,width:80,height:16))
  }
  for m in f.enemies where m.x>f.camera-200 && m.x<f.camera+1160 {
   if m.targetable {shadow(m.x)}
   if let a=m.actor {a.paint(c,a.pose(m.action,m.age),m.x,452-m.y,0.94,-m.facing)}
   else if m.targetable {rect(c,R(x:m.x-54,y:399-m.y,width:108,height:48),ink);text(m.key,m.x,412-m.y,12,gold,true)}
   if m.targetable {rect(c,R(x:m.x-30,y:460,width:60,height:5),ink);rect(c,R(x:m.x-30,y:460,width:60*Double(m.hp)/Double(m.maximum),height:5),.systemRed)}
  }
  for p in f.party where p.hp>0 {
   shadow(p.x);c.setAlpha(p.hurt%6>2 ? 0.55:1)
   p.actor.paint(c,p.actor.pose(p.action,p.frame),p.x,452-p.y,0.94,p.facing);c.setAlpha(1)
   text("P\(p.index+1)",p.x,460,13,palette[p.index],true)
  }
  for s in f.swings {
   c.setStrokeColor(s.color.withAlphaComponent(Double(s.t)/12).cgColor);c.setLineWidth(Double(s.t))
   c.move(to:CGPoint(x:s.x,y:s.y+45));c.addQuadCurve(to:CGPoint(x:s.x+s.dir*s.reach,y:s.y),control:CGPoint(x:s.x+s.dir*s.reach*0.75,y:s.y-65));c.strokePath()
  }
  for p in f.popups {text(p.text,p.x,p.y,24,p.color,true)}
  c.restoreGState()
  for p in f.party {
   let x=18+Double(p.index)*310
   rect(c,R(x:x,y:15,width:298,height:76),ink,11)
   text("P\(p.index+1)   \(roles[p.role].replacingOccurrences(of:"_",with:" "))    Lv. \(p.level)",x+13,22,16,palette[p.index])
   for (i,n) in [p.hp,p.mp].enumerated(){
    let y=49+Double(i)*18
    rect(c,R(x:x+13,y:y,width:224,height:10),.darkGray)
    rect(c,R(x:x+13,y:y,width:2.24*Double(n),height:10),i==0 ? .systemGreen:.cyan)
    text(String(n),x+250,y-4,13)
   }
  }
  rect(c,R(x:0,y:503,width:960,height:37),ink,0)
  text("\(id)   \(stageNames[id-1])      •      Wave  \(f.wave) / \(f.encounters.count)     KOs  \(f.kills)",20,511,15)
  text("C   \(classSkills[f.party[0].kind])       M   Music       Esc   Pause",584,511,14)
  if let boss=f.enemies.first(where:{$0.boss}){
   rect(c,R(x:310,y:100,width:340,height:42),ink)
   text(boss.key,480,103,15,gold,true)
   rect(c,R(x:320,y:128,width:320*Double(boss.hp)/Double(boss.maximum),height:6),.systemRed)
  }
  if !f.enemies.contains(where:{$0.targetable}) {text("GO  →",870,120,23,gold,true)}
  if f.state>0 {
   rect(c,R(x:120,y:190,width:720,height:160),ink,16)
   text(["","Paused","Party defeated","Stage clear","Script stopped"][f.state],480,213,32,gold,true)
   text(f.errorMessage,480,260,13,.white,true)
   text("Return   "+["","Resume","Retry","Next stage","Retry"][f.state]+"       Esc   Stage select",480,293,19,.white,true)
  }
 }
}
