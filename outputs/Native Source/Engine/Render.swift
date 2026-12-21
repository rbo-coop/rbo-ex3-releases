import AppKit
typealias R = CGRect
let files=URL(fileURLWithPath:CommandLine.arguments[0]).deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Resources")
func url(_ s:String)->URL {files.appendingPathComponent(s)}

let assets=try! GameData(url("DATA"))
func read(_ key:String)->Data {try! assets.data(key)}
func bitmap(_ d:Data,_ start:Int,_ w:Int,_ h:Int)->CGImage {
 CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:w*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:start==20 ? [.byteOrder32Big,CGBitmapInfo(rawValue:CGImageAlphaInfo.last.rawValue)]:[.byteOrder32Little,CGBitmapInfo(rawValue:CGImageAlphaInfo.first.rawValue)],provider:CGDataProvider(data:d.subdata(in:start..<start+w*h*4) as CFData)!,decode:nil,shouldInterpolate:true,intent:.defaultIntent)!
}
func img(_ name:String)->CGImage {let d=read(name+".IMG");return bitmap(d,20,d.int(12),d.int(16))}
func draw(_ c:CGContext,_ im:CGImage,_ r:R){
 c.saveGState();c.translateBy(x:r.minX,y:r.maxY);c.scaleBy(x:1,y:-1);c.draw(im,in:R(origin:.zero,size:r.size));c.restoreGState()
}
class Actor {
 var pages=[CGImage](), frames=[[([Int],CGImage)]]()
 init?(_ name:String,_ count:Int){
 guard assets.index[name.uppercased()+".DAT"] != nil else{return}
 let d=read(name+".DAT")
 guard d.count>=64 else{return nil}
 let b=d.int(40)
 guard b>0 && b+0x8cbc<=d.count else{return nil}
 let t=b+d.int(b+0x8cb8)
 guard t>=0 && t+28<=d.count && (1...64).contains(d.int(t+24)) && t+28+4*d.int(t+24)<=d.count else{return nil}
 for i in 0..<d.int(t+24) {
 let off=t+d.int(t+28+i*4),end=i+1==d.int(t+24) ? b+d.int(44):t+d.int(t+32+i*4)
 guard off>=0 && end>off && end<=d.count else{return nil}
 let w=Int(sqrt(Double((end-off)/4)))
 pages.append(bitmap(d,off,w,w))
 }
 let motion=(try? assets.data(name+".DT2")) ?? d
 if motion.count>0xc98 {
 let start=motion.int(32)
 if start>0 && start+3160<=motion.count {
  for i in 0..<256 {
   let x=start+88+i*12,n=motion.int(x),p=motion.int(x+8)
   if !(1...500).contains(n) || p<0 || start+3160+(p+n)*300>motion.count {continue}
   var length=0,sequence=[(Int,Int)]()
   for j in 0..<n {
    let k=start+3160+300*(p+j)
    let pose=motion.int(k)&65535
    length+=min(180,max(1,(motion.int(k+4)>>16)&65535))
    if pose<1000 {sequence.append((length,pose));required.insert(pose)}
   }
   if !sequence.isEmpty {actions[i]=sequence}
  }
 }
 }
 frames=Array(repeating:[],count:1000)
 for i in required {
 var parts=[([Int],CGImage)]()
 let p=b+d.int(b+24+i*4)
 if p>=b+0x8cbc && p+3680<=t {for k in 0..<40 {
 let a=(0..<23).map{d.int(p+k*92+$0*4)}
 if a[2]<=0 || a[3]<=0 || !pages.indices.contains(a[10]) {continue}
 let page=pages[a[10]],u=page.width/256
 if let piece=page.cropping(to:R(x:a[11]*u,y:a[12]*u,width:a[13]*u,height:a[14]*u)) {parts.append((a,piece))}
 }}
 frames[i]=parts
 }
 fallback=frames.firstIndex{!$0.isEmpty} ?? 0
 }
 var fallback=0
 var actions=[Int:[(Int,Int)]](),required=Set<Int>(0..<8)
 func pose(_ action:Int,_ tick:Int)->Int {
 guard let seq=actions[action] ?? actions[0],let end=seq.last else {return fallback}
 let f=tick%end.0
 return seq.first{$0.0>f}?.1 ?? fallback
 }
 func paint(_ c:CGContext,_ frame:Int,_ x:Double,_ y:Double,_ scale:Double,_ dir:Double){
 c.saveGState();c.translateBy(x:x,y:y);c.scaleBy(x:scale*dir,y:scale)
 let pose=frames[frame%frames.count]
 for (a,piece) in (pose.isEmpty ? frames[fallback]:pose).reversed(){
 c.saveGState();c.translateBy(x:Double(a[0]+a[2]/2),y:Double(a[1]+a[3]/2))
 c.rotate(by:-Double(a[7])*Double.pi/5000)
 c.scaleBy(x:Double(a[5])*(a[4]&1==1 ? -0.001:0.001),y:Double(a[6])/1000)
 draw(c,piece,R(x:-a[2]/2,y:-a[3]/2,width:a[2],height:a[3]));c.restoreGState()
 }
 c.restoreGState()
 }
}
func save(_ c:CGContext,_ path:String){
 try! NSBitmapImageRep(cgImage:c.makeImage()!).representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:path))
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
