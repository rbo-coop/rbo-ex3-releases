import AppKit
let lookup=ScriptVM(try! assets.module("CHARA_FILE.FOB"))
func nameFor(_ id:Int)->String {
    (try? lookup.characterPath(id).split(separator:"\\").last?.uppercased()) ?? ""
}
if CommandLine.arguments.contains("--scenes"){
    let c=CGContext(data:nil,width:1200,height:1125,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:1)!
    c.translateBy(x:0,y:1125);c.scaleBy(x:1,y:-1)
    for id in 1...15 {
        try autoreleasepool {
            let vm=try assets.stage(id),scene=Scene()
            _=try vm.roster()
            try vm.run("StageInit");scene.process(vm)
            for _ in 0..<8 {try vm.run("StageMainCallback");try vm.tickWaves();scene.process(vm)}
            print(id,scene.width,scene.pages.count,scene.layers.count,scene.missing,scene.sounds[5] ?? [:])
            c.saveGState();c.translateBy(x:Double((id-1)%3)*400,y:Double((id-1)/3)*225);c.scaleBy(x:400/960.0,y:400/960.0)
            c.clip(to:R(x:0,y:0,width:960,height:540))
            scene.paint(c,0);c.restoreGState()
        }
    }
    save(c,CommandLine.arguments.last!);exit(0)
}
let roles=["Swordman","Archer","Magician","Acolyte","Merchant","Thief","Novice"].flatMap{[$0+"_M",$0+"_F"]}
if CommandLine.arguments.contains("--actors") {
 let c=CGContext(data:nil,width:960,height:760,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:1)!
 c.translateBy(x:0,y:760);c.scaleBy(x:1,y:-1)
 for (i,key) in (roles+[25,89,84,85,117,181,182,43,34,27,72,59,183,180,130,141,204,232,235,249].map(nameFor)).enumerated(){
  autoreleasepool {
   let actor=Actor(key,6)
   print(i,key,actor?.actions.count ?? -1)
   actor?.paint(c,actor?.pose(0,0) ?? 0,Double(i%7)*136+68,Double(i/7)*150+138,0.72,1)
  }
 }
 save(c,CommandLine.arguments.last!);exit(0)
}
if testing {
 for id in 1...15 {
    try autoreleasepool {
        let f=try Fight(id,[(id-1)%14],Array(repeating:0,count:14))
        for _ in 0..<32000 {
            if f.state != 0 {break}
            let p=f.party[0]
            let closest=f.enemies.filter{$0.targetable}.min{abs($0.x-p.x)<abs($1.x-p.x)}
            var keys:Set<UInt16>=[124]
            if let m=closest,abs(m.x-p.x)<150 {
                let sign=m.x>=p.x ? 1.0:-1.0
                keys=p.facing==sign ? [7,8]:(sign==1 ? [124]:[123])
            }
            f.step(keys)
        }
        print(id,f.state,f.clock,f.wave,f.encounters.count,Int(f.party[0].x),Int(f.end),f.party[0].hp,f.kills,f.enemies.prefix(3).map{($0.key,$0.spawn.group,Int($0.x),Int($0.y))},f.vm.waves.mapValues{w in (0..<5).map{(try? f.vm.read(w.cursor+4*$0)) ?? -999}},f.vm.switches.filter{$0.key<4},f.errorMessage)
    }
 }
 exit(0)
}
if CommandLine.arguments.contains("--trace"){
 for id in 1...15 {
  let vm=try assets.stage(id)
  for (offset,group) in vm.waveOffsets(){
   let records=vm.sample(offset)
   if !records.isEmpty {print(id,offset,group,records.count,Set(records.map{nameFor($0.id)}).sorted())}
  }
 }
 exit(0)
}
let app=NSApplication.shared
app.setActivationPolicy(.regular)
let menu=NSMenu();let item=menu.addItem(withTitle:"RBO",action:nil,keyEquivalent:"")
let sub=NSMenu();sub.addItem(withTitle:"Quit RBO",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q");item.submenu=sub;app.mainMenu=menu
let box=R(x:0,y:0,width:960,height:540)
let window=NSWindow(contentRect:box,styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
window.title="Ragnarok Battle Offline · EX3 Native Arcade"
window.contentAspectRatio=box.size;window.contentMinSize=NSSize(width:640,height:360)
let game=Game(frame:box);window.contentView=game;window.center()
game.setup()
if CommandLine.arguments.contains("--smoke"){
 for k in [0,36,124,6] {
 if k != 0 {game.press(UInt16(k))}
 for _ in 0..<(k==124 ? 110:9) {game.tick()}
 let rep=game.bitmapImageRepForCachingDisplay(in:box)!
 game.cacheDisplay(in:box,to:rep)
 try rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments.last!+String(k)+".png"))
 }
 precondition(game.fight!.party[0].x>400 && game.fight!.enemies.contains{$0.hp<$0.maximum})
 game.press(53);precondition(game.fight?.state==1);game.press(36);precondition(game.fight?.state==0)
 game.press(53);game.press(53);game.press(20);game.press(125);game.press(36)
 precondition(game.fight?.party.count==3 && game.fight?.stage==2)
 game.press(2);game.press(37)
 for _ in 0..<25 {game.tick()}
 precondition(game.fight!.party[1].x>200 && game.fight!.party[2].x>150)
 exit(0)
}
window.makeKeyAndOrderFront(nil);window.makeFirstResponder(game)
let observer=NotificationCenter.default.addObserver(forName:NSWindow.willCloseNotification,object:window,queue:nil){_ in NSApp.terminate(nil)}
app.activate(ignoringOtherApps:true);game.start();app.run()
