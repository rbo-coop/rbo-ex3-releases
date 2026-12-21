import Foundation

struct Command {
    let id:Int, parameters:[Int], sequence:[Int], terminator:Int, option:Int, conditions:[[Int]]
    var mirrored:[Int] {sequence.map { ($0 & ~3) | (($0 & 1)<<1) | (($0 & 2)>>1) }}
}
extension GameData {
    func module(_ key:String)throws->StageModule {try StageModule(data(key),key)}
    func commands() throws -> [Command] {
        let vm=ScriptVM(try module("WAZA_COMMAND.FOB"))
        try vm.run("SetCommandTable")
        var p=try vm.output()
        func next()throws->Int {defer{p+=4};return try vm.read(p)}
        var result=[Command]()
        while true {
            let id=try next()
            if id == -1 {return result}
            let args=try (0..<5).map{_ in try next()}
            var seq=[Int](),value=try next()
            while ![254,255,65535].contains(value) {seq.append(value);value=try next()}
            let option=try next()
            var conditions=[[Int]]()
            while true {
                let kind=try next()
                if kind == -1 {break}
                guard kind==0 || kind==1 else {throw Issue.corrupt("command condition")}
                conditions.append([kind]+(try (0..<(kind==0 ? 1:3)).map{_ in try next()}))
            }
            result.append(Command(id:id,parameters:args,sequence:seq.reversed(),terminator:value,option:option,conditions:conditions))
        }
    }
    func stage(_ id:Int)throws->ScriptVM {
        ScriptVM(try module(String(format:"STAGE%02d.FOB",id)))
    }
}
extension ScriptVM {
    func output()throws->Int {try read(module.program.count+256)}
    func characterPath(_ id:Int)throws->String {
        guard let offset=module.indexed.first?.first else {throw Fault.missing("actor index")}
        try store(module.program.count+256,id)
        try execute(offset)
        let p=try output()
        guard p>=0 && p<memory.count else {throw Fault.bounds(p)}
        return String(decoding:memory[p...].prefix{$0 != 0},as:UTF8.self)
    }
    func roster()throws->[Int] {
        try run("SetLoadCharaList")
        let p=try output()
        loaded=try (0..<40).map{try read(p+$0*4)};return loaded.filter{$0 != -1}
    }
}
