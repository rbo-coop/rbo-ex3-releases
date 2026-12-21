import Foundation

// FOB virtual machine. Script addresses are offsets, never native pointers.
final class ScriptVM {
    enum Fault: Error { case bounds(Int), stack(Int), unsupported(Int,Int,Int), limit, arithmetic, missing(String) }
    let module: StageModule
    var memory: Data
    var pc=0, steps=0, line=0, stack=[Int](), writes=Set<Int>()
    init(_ module: StageModule) {self.module=module; memory=module.program + Data(count:512)}
    func read(_ a:Int) throws -> Int {
        guard a>=0 && a<=memory.count-4 else {throw Fault.bounds(a)}
        return Int(memory.withUnsafeBytes{$0.loadUnaligned(fromByteOffset:a,as:Int32.self)})
    }
    func store(_ a:Int,_ v:Int) throws {
        guard a>=0 && a<=memory.count-4 else {throw Fault.bounds(a)}
        memory.withUnsafeMutableBytes{$0.storeBytes(of:Int32(truncatingIfNeeded:v),toByteOffset:a,as:Int32.self)}
        writes.insert(a)
    }
    func word() throws -> Int {
        guard pc>=0 && pc<=memory.count-2 else {throw Fault.bounds(pc)}
        defer {pc+=2}
        return Int(memory[pc])+256*Int(memory[pc+1])
    }
    func immediate() throws -> Int {defer{pc+=4};return try read(pc)}
    func pop(_ indirect:Bool=false) throws -> Int {
        guard let a=stack.popLast() else {throw Fault.stack(pc)}
        return indirect ? try read(a):a
    }
    func compare(_ a:Int,_ b:Int,_ op:Int) throws -> Bool {
        guard (0...5).contains(op) else {throw Fault.unsupported(pc,25,op)}
        return [a==b,a != b,a<=b,a>=b,a<b,a>b][op]
    }
    func math(_ a:Int,_ b:Int,_ op:Int) throws -> Int {
        let n:Int
        switch op {
        case 11:n=a+b
        case 12:n=a-b
        case 13:n=a*b
        case 14,15:guard b != 0 else {throw Fault.arithmetic};n=op==14 ? a/b:a%b
        case 16:n=a<<(b&31)
        case 17:n=(a&0xffffffff)>>(b&31)
        case 18:n=a&b
        case 19:n=a|b
        case 21:n=a^b
        case 23:n=(a != 0 && b != 0) ? 1:0
        case 24:n=(a != 0 || b != 0) ? 1:0
        default:throw Fault.unsupported(pc,1,op)
        }
        return Int(Int32(truncatingIfNeeded:n))
    }
    var events=[(Int,Int,[Int])]()
    struct Entity {var group:Int;var type:Int;var variant:Int;var state:Int}
    var entities=[Entity]()
    var worldRegisters=[Int:Int]()
    var waves=[Int:Wave](),active=[Spawn](),spawns=[Spawn]()
    var playerX=200,leftEdge=0,rightEdge=640
    var seed=1
    func random(_ bound:Int)throws->Int {
        guard bound != 0 else {throw Fault.arithmetic}
        func advance()->Int {seed=(seed * -0x1521e397 + 0x3fd) & 0x7fffffff;return seed}
        let first=advance(),second=advance()
        let r=((first>>15)&65535) | (second&0x7fff0000)
        return Int(Int32(truncatingIfNeeded:UInt64(bitPattern:Int64(r*bound))/0x7fffffff)) % bound
    }
    var readyTicks=0
    var fade=0,cameraActive=0,cameraTicks=0
    var loaded=Array(repeating:-1,count:40)
    var switches=[Int:Int]()
    func outputAddress()throws->Int {
        guard try pop()==2 else {throw Fault.stack(pc)}
        return try pop()
    }
    var slots=[Int:(Int,Int)]()
    func emit(_ g:Int,_ op:Int,_ count:Int)throws {
        let args=try (0..<count).map{_ in try arg()}
        events.append((g,op,Array(args.reversed())))
    }
    func arg() throws -> Int {try pop(pop()==2)}
    func run(_ name:String) throws {
        guard let entry=module.entries.first(where:{$0.name==name}) else {throw Fault.missing(name)}
        if name=="StageMainCallback" {if readyTicks>0 {readyTicks-=1};if cameraTicks>0 {cameraTicks-=1;if cameraTicks==0 {cameraActive=0}}}
        try execute(entry.offset)
    }
    func execute(_ address:Int) throws {
        if fade>0 {fade-=1};pc=address;stack=[];steps=0
        while steps<500000 {
            guard stack.count<=512 else {throw Fault.stack(pc)}
            steps+=1
            let start=pc,group=try word()
            if group==24 || group==25 {return}
            let op=try word()
            switch (group,op) {
            case (0,0...1):let n=try immediate();guard n>=0 && n<=(memory.count-pc)/4 else {throw Fault.bounds(pc)};pc+=4*n
            case (3,0):line=try immediate()
            case (3,1):
                let address=try arg(),bank=try arg()
                guard try pop()==2, bank<0 else {throw Fault.unsupported(start,group,op)}
                try store(pop(),address)
            case (1,0...1):stack.append(try immediate())
            case (1,2),(1,3):stack.append(module.program.count+(op-2)*256)
            case (4,1):return
            case (3,2):
                let n=try immediate()
                guard n>=0 && n<=stack.count else {throw Fault.stack(pc)}
                stack.removeLast(n)
            case (6,0...1):let bound=try arg();try store(outputAddress(),random(bound))
            case (6,2):seed=try arg()
            case (6,3):try store(outputAddress(),seed)
            case (22,5):try emit(group,op,0)
            case (9,10):
                guard try pop()==2 else {throw Fault.stack(pc)}
                let src=try pop()
                guard try pop()==2 else {throw Fault.stack(pc)}
                let dest=try pop(),lo=try read(src),hi=try read(src+4)
                let time=try read(src+8),duration=try read(src+12)
                guard duration != 0 else {throw Fault.arithmetic}
                try store(dest,Int(Double(lo)+Double(hi-lo)*sin(Double(time)/Double(duration)*Double.pi/2)))
            case (13,0...1):
                let value=try op==0 ? outputAddress():arg(),index=try arg()
                if op==1 {switches[index]=value} else {let w=Wave();w.cursor=value;waves[index]=w}
                events.append((group,op,[index,value]))
            case (13,4...5):
                if op==4 {try tickWaves()}
                if op==5 {loaded=Array(repeating:-1,count:40)}
                events.append((group,op,[]))
            case (13,2),(13,6...8):
                let dest=try outputAddress(),id=try arg()
                var value=0
                switch op {
                case 2:value=id == -1 ? switches.values.reduce(0,|):switches[id,default:0]
                case 6:guard loaded.indices.contains(id) else {throw Fault.bounds(id)};value=loaded[id]
                case 7:
                    if loaded.contains(id){value=2}
                    else if let i=loaded.firstIndex(of:-1){loaded[i]=id;value=1}
                default:
                    if id == -1 {loaded=Array(repeating:-1,count:40);value=1}
                    else if let i=loaded.firstIndex(of:id){loaded[i] = -1;value=1}
                }
                try store(dest,value)
                events.append((group,op,[id,value]))
            case (15,4):try emit(group,op,5)
            case (15,6):try emit(group,op,3)
            case (15,1):cameraActive=try arg()==0 ? 0:1;cameraTicks=60;events.append((group,op,[cameraActive]))
            case (15,2):try store(outputAddress(),cameraActive)
            case (15,3):try emit(group,op,1)
            case (15,0):events.append((group,op,[try outputAddress()]))
            case (17,6):try emit(group,op,2)
            case (17,10):let dst=try outputAddress(),kind=try arg(),handle=try arg();events.append((17,10,[handle,kind,dst]))
            case (17,9):
                let dest=try outputAddress(),kind=try arg(),handle=try arg()
                guard kind==4 else {throw Fault.unsupported(start,17,op)}
                let reg=try read(dest);try store(dest,worldRegisters[reg,default:0]);events.append((group,op,[handle,kind,reg]))
            case (17,0...1):
                let dst=try outputAddress(),state=try arg(),variant=try arg(),type=try arg(),list=try arg()
                let matches=entities.filter{$0.group==list && (type == -1 || $0.type==type) && (variant == -1 || $0.variant==variant) && (state == -1 || (op==0 ? $0.state != state:$0.state==state))}
                try store(dst,op==0 ? min(1,matches.count):matches.count)
            case (17,2...3):try emit(group,op,6)
            case (15,5):cameraActive=0;try emit(group,op,0)
            case (17,4):try emit(group,op,9)
            case (11,9):
                let p=try outputAddress(),mask=try arg(),layer=try arg()
                events.append((11,9,[layer,mask]+(try (0..<9).map{try read(p+4*$0)})))
            case (11,0...11):try emit(group,op,[0,1,2,7,1,6,2,7,1,3,0,3][op])
            case (12,0...2):try emit(group,op,op==2 ? 2:3)
            case (16,0...3),(16,5),(17,5),(17,7),(14,0):
                guard try pop()==2 else {throw Fault.stack(pc)}
                let pointer=try pop()
                try emit(group,op,group==14 || (group==16 && op==1) ? 2:(group==17 && op==5 ? 5:1))
                events[events.count-1].2.append(pointer)
                if group==17 && op==5 {
                    let a=events.last!.2
                    if a[0]==0 && a[4]==2 {
                        let present=entities.contains{$0.group==0 && ($0.type==a[1] || a[1] == -1)}
                        try store(pointer,present ? 1:0)
                        if present {try store(pointer+4,playerX);try store(pointer+8,0);try store(pointer+12,0)}
                    }
                }
                if group==16 && op==2 {
                    let id=events.last!.2[0]
                    if id==7 {readyTicks=280}
                    if id==8 {
                        let phase=[20,80,110,150,170,230,280].firstIndex{$0 > 280-readyTicks}
                        try store(pointer,(phase ?? -1)+1)
                    }
                }
            case (20,0...4),(20,5...8):
                try emit(group,op,[1,2,1,6,3,0,0,0,1][op])
            case (18,5):try store(outputAddress(),fade==0 ? 1:0)
            case (14,1...9),(18,0...4):
                let count=group==18 ? [0,1,3,3,1][op]:[3,3,2,4,1,1,1,1,1,1][op]
                let args=try (0..<count).map{_ in try arg()}
                if group==18 && op==3 {fade=args[0]}
                events.append((group,op,Array(args.reversed())))
            case (21,1):let val=try arg(),kind=try arg(),slot=try arg();slots[slot]=(kind,val)
            case (1,9):_=try pop()
            case (1,10):
                let flag=try word(),b=try pop(flag&1 != 0),a=try pop(),operation=try word()
                let value=operation==0 ? b:try math(read(a),b,operation==107 ? 21:(operation>=105 ? operation-87:operation-89))
                try store(a,value);stack.append(a)
            case (1,20),(1,22):
                let a=try pop(word()&2 != 0)
                stack.append(op==20 ? ~a:(a==0 ? 1:0))
            case (1,11...19),(1,21),(1,23...25):
                let flag=try word(),b=try pop(flag&1 != 0),a=try pop(flag&2 != 0)
                if op==25 {stack.append(try compare(a,b,word()) ? 1:0)}
                else {stack.append(try math(a,b,op))}
            case (1,26):let b=try pop(),a=try pop();stack += [b,a]
            case (1,27):let v=try pop(word()&2 != 0);stack.append(v)
            case (2,0):
                let v=try pop(word()==2),test=try word(),target=try immediate()
                if try compare(v,0,test){pc=target}
            case (2,1):
                let value=try pop(word()==2);pc=try immediate()
                var target=try immediate();let n=try immediate()
                guard n>=0 && n<=(memory.count-pc)/8 else {throw Fault.bounds(pc)}
                for _ in 0..<n {let key=try immediate(),dest=try immediate();if key==value {target=dest;break}}
                pc=target
            case (2,2):pc=try immediate()
            case (2,3):let target=try immediate();stack += [pc,3];pc=target
            case (2,4):
                let label=try outputAddress(),file=try outputAddress()
                events.append((2,4,[file,label]))
            case (2,5),(2,6):
                if stack.isEmpty {return}
                guard try pop()==3 else {throw Fault.stack(start)}
                pc=try pop()
            default:throw Fault.unsupported(start,group,op)
            }
        }
        throw Fault.limit
    }
}
