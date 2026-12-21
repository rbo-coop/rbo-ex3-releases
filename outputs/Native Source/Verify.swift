import Foundation
@main struct Verify {
 static func main() throws {
  let dir=URL(fileURLWithPath:CommandLine.arguments[1])
  for i in 1...15 {
   let vm=ScriptVM(try StageModule(dir.appendingPathComponent(String(format:"STAGE%02d.FOB",i))))
   do {
    try vm.run(CommandLine.arguments.count>2 ? CommandLine.arguments[2]:"SetLoadCharaList")
    print(i,vm.steps,"events",vm.events.count,vm.stack.count)
   } catch {print(i,vm.steps,vm.line,error)}
  }
 }
}
