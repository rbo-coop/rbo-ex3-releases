import Foundation

// EX3 FOB module layout recovered from the data files and loader at 0x427c70.
struct StageModule {
    struct Entry {
        let name: String
        let offset: Int
    }
    let program: Data
    let entries: [Entry]
    let indexed: [[Int]]
    enum LoadError: Error { case malformed(String) }
    init(_ url: URL) throws {
        try self.init(Data(contentsOf:url), url.lastPathComponent)
    }
    init(_ bytes:Data,_ label:String) throws {
        let invalid = LoadError.malformed(label)
        func word(_ p: Int) throws -> Int {
            guard p >= 0, p <= bytes.count - 4 else { throw invalid }
            return Int(bytes.withUnsafeBytes { UInt32(littleEndian: $0.loadUnaligned(fromByteOffset: p, as: UInt32.self)) })
        }
        let count = try word(0)
        let tableEnd = 4 + 36 * count
        let n = try word(tableEnd)
        var lengthPosition = tableEnd + 4
        var lists=[[Int]]()
        for _ in 0..<n {
            let count=try word(lengthPosition)
            lengthPosition+=4
            guard count<=(bytes.count-lengthPosition)/4 else {throw invalid}
            lists.append(try (0..<count).map{Int(Int32(truncatingIfNeeded:try word(lengthPosition+4*$0)))})
            lengthPosition+=4*count
        }
        indexed=lists
        let length = try word(lengthPosition)
        let start = lengthPosition + 4
        guard start + length == bytes.count else { throw invalid }
        var functions = [Entry]()
        for i in 0..<count {
            let p = 4 + i*36
            let name = String(decoding: bytes[p..<p+32].prefix { $0 != 0 }, as: UTF8.self)
            let offset = try word(p+32)
            guard !name.isEmpty, offset < length, offset % 2 == 0 else { throw invalid }
            functions.append(Entry(name: name, offset: offset))
        }
        entries = functions

        program = bytes.subdata(in: start..<bytes.count)
    }
}

#if AUDIT
@main
struct StageAudit {
    static func main() throws {
        let directory = URL(fileURLWithPath: CommandLine.arguments[1])
        print("stage,bytecode_bytes,entry,byte_offset")
        for id in 1...15 {
            let name = String(format:"STAGE%02d.FOB", id)
            let stage = try StageModule(directory.appendingPathComponent(name))
            for entry in stage.entries {
                print("\(name),\(stage.program.count),\(entry.name),\(entry.offset)")
            }
        }
    }
}
#endif
extension Data {
 func int(_ i:Int)->Int { Int(withUnsafeBytes{$0.loadUnaligned(fromByteOffset:i,as:Int32.self)}) }
}
