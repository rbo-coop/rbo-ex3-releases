import AppKit
typealias R = CGRect
extension Data {
 func int(_ i:Int)->Int { Int(withUnsafeBytes{$0.loadUnaligned(fromByteOffset:i,as:Int32.self)}) }
}
let files=URL(fileURLWithPath:CommandLine.arguments[0]).deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Resources")
func url(_ s:String)->URL {files.appendingPathComponent(s)}
if CommandLine.arguments.contains("--pack") {
 let base=URL(fileURLWithPath:CommandLine.arguments.last!)
 for arc in ["DATA01","DATA02","BG01","SE","BGM","CG"] {
 let d=try Data(contentsOf:base.appendingPathComponent(arc+".PAC"),options:.alwaysMapped)
 let n=(d.int(4) & 0xffffffff) ^ 0xe3df59ac
 var pos=8+68*n
 for i in 0..<n {
 let j=8+68*i
 var bytes=[UInt8](); for k in 0..<59 {let v=d[j+k] ^ UInt8(truncatingIfNeeded:61+3*i*k); if v==0 {break}; bytes.append(v)};let name=String(decoding:bytes,as:UTF8.self)
 let len=(d.int(j+64) & 0xffffffff) ^ 0xe3df59ac
 if ["SWORDMAN_M.DAT","PORING.DAT","POPORING.DAT","BG01_01_01.IMG","BG01_02_01.IMG","BG01_03_01.IMG","TITLE.IMG","HIT01.WAV","HIT03.WAV","PROWAV02.WAV"].contains(name) {try d[pos..<pos+len].write(to:url(name))}
 pos+=len
 }
 precondition(pos==d.count)
 }
 exit(0)
}
func read(_ s:String)->Data {try! Data(contentsOf:url(s))}
func bitmap(_ d:Data,_ start:Int,_ w:Int,_ h:Int)->CGImage {
 CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:w*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:[.byteOrder32Little,CGBitmapInfo(rawValue:CGImageAlphaInfo.first.rawValue)],provider:CGDataProvider(data:d.subdata(in:start..<start+w*h*4) as CFData)!,decode:nil,shouldInterpolate:true,intent:.defaultIntent)!
}
func img(_ name:String)->CGImage {let d=read(name+".IMG");return bitmap(d,20,d.int(12),d.int(16))}
func draw(_ c:CGContext,_ im:CGImage,_ r:R){
 c.saveGState();c.translateBy(x:r.minX,y:r.maxY);c.scaleBy(x:1,y:-1);c.draw(im,in:R(origin:.zero,size:r.size));c.restoreGState()
}
class Actor {
 var pages=[CGImage](), frames=[[([Int],CGImage)]]()
 init(_ name:String,_ count:Int){
 let d=read(name+".DAT"), b=d.int(40), t=b+d.int(b+0x8cb8)
 for i in 0..<d.int(t+24) {
 let off=t+d.int(t+28+i*4),end=i+1==d.int(t+24) ? b+d.int(44):t+d.int(t+32+i*4)
 let w=Int(sqrt(Double((end-off)/4)))
 pages.append(bitmap(d,off,w,w))
 }
 for i in 0..<count {
 var parts=[([Int],CGImage)]()
 let p=b+d.int(b+24+i*4)
 if p>b {for k in 0..<40 {
 let a=(0..<23).map{d.int(p+k*92+$0*4)}
 if a[2]<=0 || a[3]<=0 || !pages.indices.contains(a[10]) {continue}
 if let piece=pages[a[10]].cropping(to:R(x:a[11]*2,y:a[12]*2,width:a[2],height:a[3])) {parts.append((a,piece))}
 }}
 frames.append(parts)
 }
 }
 func paint(_ c:CGContext,_ frame:Int,_ x:Double,_ y:Double,_ scale:Double,_ dir:Double){
 c.saveGState();c.translateBy(x:x,y:y);c.scaleBy(x:scale*dir,y:scale)
 for (a,piece) in frames[frame].reversed(){
 c.saveGState();c.translateBy(x:Double(a[0]+a[13]),y:Double(a[1]+a[14]))
 c.rotate(by:-Double(a[7])*Double.pi/5000)
 c.scaleBy(x:Double(a[5])*(a[4]&1==1 ? -0.001:0.001),y:Double(a[6])/1000)
 draw(c,piece,R(x:-a[13],y:-a[14],width:a[2],height:a[3]));c.restoreGState()
 }
 c.restoreGState()
 }
}
let hero=Actor("SWORDMAN_M",128), pink=Actor("PORING",8),green=Actor("POPORING",8)
func save(_ c:CGContext,_ path:String){
 try! NSBitmapImageRep(cgImage:c.makeImage()!).representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:path))
}
if CommandLine.arguments.contains("--poses"){
 let c=CGContext(data:nil,width:1280,height:900,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:1)!
 c.translateBy(x:0,y:900);c.scaleBy(x:1,y:-1)
 for i in 0..<136 {(i<128 ? hero:pink).paint(c,i%128,Double(i%16)*80+40,Double(i/16)*100+80,0.42,1)}
 save(c,CommandLine.arguments.last!);exit(0)
}
let fields=["BG01_01_01","BG01_02_01","BG01_03_01"].map(img)
let logo=img("TITLE").cropping(to:R(x:10,y:4,width:515,height:166))!
class Mob {
 var x:Double,life:Int,age:Int,stun=0
 let big:Bool
 init(_ pos:Double,_ i:Int){x=pos;big=i==8;life=big ? 12:2+i%2;age=i*21}
 var jump:Double {max(0,sin(Double(age%100)*0.085)) * (age%100<37 ? 62:0)}
}
class Battle {
 var x=230.0,y=0.0,velocity=0.0,dir=1.0,health=100,t=0,atk=0,hurt=0,charge=0,heavy=false
 var keys=Set<UInt16>(),mode=0,foes=[Mob](),walk=false
 var hit:NSSound?,damage:NSSound?
 init(){for i in 0..<9 {foes.append(Mob(610+Double(i)*288,i))}}
 func tick(){
 guard mode==1 else{return}
 t+=1;hurt=max(0,hurt-1);atk=max(0,atk-1)
 let dx=(keys.contains(124)||keys.contains(2) ? 1.0:0)-(keys.contains(123)||keys.contains(0) ? 1.0:0)
 walk=dx != 0 && atk==0
 if walk {dir=dx;x=max(70,min(3260,x+dx*5.8))}
 if (keys.contains(49)||keys.contains(126)) && y==0 {velocity=16}
 y=max(0,y+velocity);velocity-=0.8
 if atk==0 && (keys.contains(6)||keys.contains(7)){
 heavy=keys.contains(7);atk=heavy ? 36:22
 }
 for m in foes {
 let dist=m.x-x,sign=dist>0 ? 1.0:-1.0
 if abs(dist)>630 {continue}
 m.age+=1;m.stun=max(0,m.stun-1)
 if atk==(heavy ? 22:14) && dist*dir > -48 && abs(dist)<(heavy ? 225:183) && abs(y-m.jump)<106 {
 m.life-=heavy ? 3:1;m.stun=18;m.x=min(3270,m.x+dir*(m.big ? 32:85));hit?.stop();hit?.play();charge+=1;continue
 }
 if m.stun>0 {continue}
 if abs(dist)>40 {m.x-=sign*(m.jump>0 ? 3.6:1.1)}
 if hurt==0 && abs(dist)<(m.big ? 108:65) && abs(y-m.jump)<62 {
 health=max(0,health-(m.big ? 20:10));hurt=65;x=max(70,min(3260,x-sign*48));damage?.play()
 }
 }
 foes.removeAll{$0.life<=0}
 if foes.isEmpty {mode=3}
 if health==0 {mode=4}
 }
}
func rect(_ c:CGContext,_ r:R,_ color:NSColor,_ radius:Double=6){
 c.setFillColor(color.cgColor);c.addPath(CGPath(roundedRect:r,cornerWidth:radius,cornerHeight:radius,transform:nil));c.fillPath()
}
let ink=NSColor(calibratedRed:0.06,green:0.09,blue:0.17,alpha:0.91)
let gold=NSColor(calibratedRed:1,green:0.83,blue:0.36,alpha:1)
func text(_ s:String,_ x:Double,_ y:Double,_ size:Double,_ color:NSColor = .white,_ center:Bool=false){
 let a:[NSAttributedString.Key:Any]=[.font:NSFont.systemFont(ofSize:size,weight:.bold),.foregroundColor:color]
 let str=s as NSString
 str.draw(at:NSPoint(x:x-(center ? str.size(withAttributes:a).width/2:0),y:y),withAttributes:a)
}
func render(_ b:Battle,_ c:CGContext){
 let camera=max(0,min(2400,b.x-340))
 c.setFillColor(NSColor(calibratedRed:0.52,green:0.82,blue:1,alpha:1).cgColor);c.fill(R(x:0,y:0,width:960,height:540))
 for (i,f) in fields.enumerated(){draw(c,f,R(x:Double(i)*1120-camera,y:-20,width:1121,height:560))}
 func shadow(_ x:Double,_ w:Double){c.setFillColor(NSColor.black.withAlphaComponent(0.26).cgColor);c.fillEllipse(in:R(x:x-w/2,y:450,width:w,height:18))}
 for m in b.foes where m.x-camera<1100 && m.x-camera > -140 {
 let pos=m.x-camera,scale=m.big ? 1.55:0.85
 shadow(pos,95*scale)
 let frame=m.stun>0 ? 7:(m.jump>0 ? 5:m.age/10%4)
 let actor=m.big ? green:pink
 actor.paint(c,frame,pos,456-m.jump,scale,pos>b.x-camera ? 1:-1)
 if m.stun>0 || m.big {rect(c,R(x:pos-36,y:436-m.jump-70*scale,width:72,height:8),ink,4);rect(c,R(x:pos-34,y:438-m.jump-70*scale,width:68*Double(m.life)/(m.big ? 12:3),height:4),gold,2)}
 }
 let pos=b.x-camera
 shadow(pos,108)
 var frame=b.walk ? [7,8,9,10,11,12,13,14][b.t/5%8]:[0,1,0,2][b.t/14%4]
 if b.y>0 {frame=b.velocity>0 ? 31:33}
 if b.hurt>51 {frame=58}
 if b.atk>0 {
 let u=(b.heavy ? 36-b.atk:22-b.atk)
 frame=(b.heavy ? 112:92)+min(7,u/(b.heavy ? 4:3))
 if abs(b.atk-(b.heavy ? 22:14))<5 {
 c.saveGState();c.translateBy(x:pos,y:365-b.y);c.scaleBy(x:b.dir,y:1)
 c.setStrokeColor(gold.cgColor);c.setLineWidth(6);c.addArc(center:.zero,radius:b.heavy ? 175:144,startAngle:-0.94,endAngle:0.56,clockwise:false);c.strokePath();c.restoreGState()
 }
 }
 c.saveGState();if b.hurt%8>4 {c.setAlpha(0.48)}
 hero.paint(c,frame,pos,456-b.y,0.94,b.dir);c.restoreGState()
 if b.mode==0 {
 rect(c,R(x:0,y:0,width:960,height:540),NSColor.black.withAlphaComponent(0.21),0)
 draw(c,logo,R(x:185,y:38,width:590,height:190))
 rect(c,R(x:301,y:250,width:358,height:62),ink,14)
 text("Press Return to start",480,263,27,gold,true)
 } else {
 rect(c,R(x:20,y:20,width:292,height:73),ink,12)
 text("SWORDMAN",36,29,17);text("\(b.health) HP",211,29,17,gold)
 rect(c,R(x:36,y:59,width:258,height:15),.darkGray)
 if b.health>0 {rect(c,R(x:36,y:59,width:2.58*Double(b.health),height:15),.systemGreen)}
 rect(c,R(x:657,y:20,width:283,height:51),ink,12)
 text("Prontera  •  \(9-b.foes.count) / 9 cleared",798,33,18,.white,true)
 if b.mode != 1 {
 rect(c,R(x:248,y:189,width:464,height:146),ink,16)
 text([2:"Paused",3:"Stage clear!",4:"Game over"][b.mode]!,480,209,38,gold,true)
 text(b.mode==2 ? "Escape to resume":"Return to play again",480,277,20,.white,true)
 }
 }
 rect(c,R(x:0,y:494,width:960,height:46),ink,0)
 text("← →  Move      Space  Jump      Z  Attack      X  Heavy attack      Esc  Pause      M  Music",480,505,17,.white,true)
}
if CommandLine.arguments.contains("--test"){
 let b=Battle();b.mode=1;b.keys=[124,7]
 for _ in 0..<3600 {if let m=b.foes.first {b.keys=m.x-b.x>155 ? [124]:[7]};b.tick()}
 print("mode",b.mode,"remaining",b.foes.count,"hp",b.health)
 precondition(b.mode==3)
 let q=Battle();q.mode=1;for _ in 0..<1800 {q.tick()};precondition(q.mode==4)
 exit(0)
}
final class Game:NSView {
 var b=Battle()
 let music=NSSound(contentsOf:url("PROWAV02.WAV"),byReference:false)
 var timer:Timer?
 override var isFlipped:Bool {true}
 override var acceptsFirstResponder:Bool {true}
 func start(){
 music?.loops=true;music?.volume=0.25
 timer=Timer.scheduledTimer(withTimeInterval:1/60,repeats:true){[weak self] _ in
 guard let self=self else{return}
 if self.window?.isKeyWindow != true {self.b.keys.removeAll();if self.b.mode==1 {self.b.mode=2}}
 self.b.tick();self.needsDisplay=true
 }
 }
 override func keyDown(with e:NSEvent){
 if e.isARepeat{return}
 switch e.keyCode {
 case 36,76:
 if b.mode==0 || b.mode>=3 {b=Battle();b.mode=1;b.hit=NSSound(contentsOf:url("HIT01.WAV"),byReference:false);b.damage=NSSound(contentsOf:url("HIT03.WAV"),byReference:false);music?.play()}
 case 53: if b.mode==1 || b.mode==2 {b.mode=3-b.mode;b.keys.removeAll()}
 case 46: if music?.isPlaying==true {music?.pause()}else{if music?.resume() != true {music?.play()}}
 default:b.keys.insert(e.keyCode)
 }
 }
 override func keyUp(with e:NSEvent){b.keys.remove(e.keyCode)}
 override func draw(_ dirtyRect:NSRect){
 let c=NSGraphicsContext.current!.cgContext
 c.saveGState();c.scaleBy(x:bounds.width/960,y:bounds.height/540);render(b,c);c.restoreGState()
 }
}
let app=NSApplication.shared
app.setActivationPolicy(.regular)
let menu=NSMenu();let item=menu.addItem(withTitle:"RBO",action:nil,keyEquivalent:"")
let sub=NSMenu();sub.addItem(withTitle:"Quit RBO",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q");item.submenu=sub;app.mainMenu=menu
let box=R(x:0,y:0,width:960,height:540)
let window=NSWindow(contentRect:box,styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
window.title="Ragnarok Battle Offline · Prontera Practice"
window.contentAspectRatio=box.size;window.contentMinSize=NSSize(width:640,height:360)
let game=Game(frame:box);window.contentView=game;window.center()
if CommandLine.arguments.contains("--smoke"){
 for k in [36,124,6] {
 let event=NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[],timestamp:0,windowNumber:window.windowNumber,context:nil,characters:"",charactersIgnoringModifiers:"",isARepeat:false,keyCode:UInt16(k))!
 game.keyDown(with:event)
 if k==124 {for _ in 0..<44 {game.b.tick()}}
 if k==6 {for _ in 0..<9 {game.b.tick()}}
 let rep=game.bitmapImageRepForCachingDisplay(in:box)!
 game.cacheDisplay(in:box,to:rep)
 try! rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments.last!+String(k)+".png"))
 }
 precondition(game.b.x>400 && game.b.atk>0 && game.b.mode==1)
 exit(0)
}

window.makeKeyAndOrderFront(nil);window.makeFirstResponder(game)
let observer=NotificationCenter.default.addObserver(forName:NSWindow.willCloseNotification,object:window,queue:nil){_ in NSApp.terminate(nil)}
app.activate(ignoringOtherApps:true);game.start();app.run()
