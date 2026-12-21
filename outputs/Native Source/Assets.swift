import Foundation
struct GameData {
    struct Slice {let file: URL; let offset: Int; let size: Int}
    var index = [String:Slice]()
    enum Issue:Error { case corrupt(String),missing(String) }
    init(_ root:URL) throws {
        for archive in ["BG01","BG02","CG","DATA01","DATA02","BGM","SE","ETC","Update01","Ex1Disc","Ex2Disc","Ex3Disc"] {
            let file=root.appendingPathComponent(archive+(archive=="Ex3Disc" ? ".pac":".PAC"))
            let data=try Data(contentsOf:file,options:.alwaysMapped)
            func size(_ p:Int)->Int {
                Int(data.withUnsafeBytes{$0.loadUnaligned(fromByteOffset:p,as:UInt32.self)} ^ 0xe3df59ac)
            }
            guard data.count>=8 else {throw Issue.corrupt(archive)}
            let count=size(4)
            var offset=8+68*count
            guard offset<=data.count else {throw Issue.corrupt(archive)}
            for i in 0..<count {
                let j=8+i*68
                var name=[UInt8]()
                for k in 0..<59 {
                    let ch=data[j+k] ^ UInt8(truncatingIfNeeded:61+3*i*k)
                    if ch==0 {break}
                    name.append(ch)
                }
                let len=size(j+64)
                index[String(decoding:name,as:UTF8.self).uppercased()]=Slice(file:file,offset:offset,size:len)
                offset+=len
            }
            guard offset==data.count else {throw Issue.corrupt(archive)}
        }
        for sub in ["Script","Chara","CG"] {
            let folder=root.appendingPathComponent(sub)
            guard let walker=FileManager().enumerator(at:folder,includingPropertiesForKeys:[.fileSizeKey]) else {continue}
            for case let file as URL in walker where ["FOB","IMG","DT2","DAT"].contains(file.pathExtension.uppercased()) {
                let len=try file.resourceValues(forKeys:[.fileSizeKey]).fileSize!
                index[file.lastPathComponent.uppercased()]=Slice(file:file,offset:0,size:len)
            }
        }
    }
    func data(_ key:String)throws->Data {
        guard let s=index[key.uppercased()] else {throw Issue.missing(key)}
        let f=try FileHandle(forReadingFrom:s.file)
        defer {try? f.close()}
        try f.seek(toOffset:UInt64(s.offset))
        guard let bytes=try f.read(upToCount:s.size),bytes.count==s.size else {throw Issue.corrupt(key)}
        return bytes
    }
}
