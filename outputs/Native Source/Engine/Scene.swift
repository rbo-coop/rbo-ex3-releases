import AppKit

struct Tile {
    var image:CGImage
    var box:CGRect
}
final class Layer {
    var tiles=[Int:Tile]()
    var x=0.0,y=0.0,origin=944.0,speed=1.0,priority=240
}
final class Scene {
    var sources=[Int:String](),pages=[Int:CGImage](),cells=[Int:CGImage](),images=[String:CGImage]()
    var layers=[Int:Layer]()
    var width=1024.0
    var sounds=[Int:[Int:String]]()
    var missing=Set<String>()
    func process(_ vm:ScriptVM) {
        for (g,op,a) in vm.events {
            func path(_ p:Int)->String {
                guard p>=0 && p<vm.memory.count else{return ""}
                return String(decoding:vm.memory[p...].prefix{$0 != 0},as:UTF8.self).split(separator:"\\").last.map{String($0).uppercased()} ?? ""
            }
            if g==14 && op==0 {sounds[a[0],default:[:]][a[1]]=path(a[2])}
            guard g==11 else {continue}
            let i=a.first ?? -1
            switch op {
            case 0:sources=[:];images=[:];cells=[:];pages=[:];layers=[:];width=1024
            case 2:sources[i]=path(a[1])
            case 3:
                guard let name=sources[i] else {continue}
                if images[name]==nil {
                    guard let d=try? assets.data(name),d.count>=20 else {missing.insert(name);continue}
                    let w=d.int(12),h=d.int(16)
                    guard (1...8192).contains(w) && (1...8192).contains(h) && d.count>=20+w*h*4 else {missing.insert(name);continue}
                    images[name]=bitmap(d,20,w,h)
                }
                pages[i]=images[name]?.cropping(to:R(x:a[1],y:a[2],width:a[3],height:a[4]))
            case 5:cells[i]=pages[a[1]]?.cropping(to:R(x:a[2],y:a[3],width:a[4],height:a[5]))
            case 6:layers[i]=Layer()
            case 7:
                guard let cell=cells[a[2]] else {continue}
                let box=R(x:a[3],y:a[4],width:a[5],height:a[6])
                layers[i]?.tiles[a[1]]=Tile(image:cell,box:box)
                width=max(width,Double(box.maxX))
            case 9:
                guard let layer=layers[i] else {continue}
                if a[1]&1 != 0 {layer.x=Double(a[2]);layer.y=Double(a[3])}
                if a[1]&2 != 0 {layer.origin=Double(a[5])}
                if a[1]&4 != 0 && a[9] != 0 {layer.speed=Double(a[6])/Double(a[9])}
                if a[1]&8 != 0 {layer.priority=a[10]}
            default:break
            }
        }
        vm.events.removeAll(keepingCapacity:true)
    }
    func paint(_ c:CGContext,_ camera:Double) {
        c.setFillColor(NSColor(calibratedRed:0.46,green:0.77,blue:0.98,alpha:1).cgColor)
        c.fill(R(x:0,y:0,width:960,height:540))
        for layer in layers.values.sorted(by:{$0.priority>$1.priority}) {
            for key in layer.tiles.keys.sorted(){
                let tile=layer.tiles[key]!,r=tile.box.offsetBy(dx:layer.x-camera*layer.speed,dy:layer.y+452-layer.origin)
                if r.maxX>0 && r.minX<960 && r.maxY>0 && r.minY<540 {draw(c,tile.image,r)}
            }
        }
    }
}
