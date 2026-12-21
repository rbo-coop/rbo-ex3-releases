import Foundation
@main struct Modules {
 static func main() throws {
  let assets=try GameData(URL(fileURLWithPath:CommandLine.arguments[1]))
  var total=0
  for file in assets.index.keys.sorted() where file.hasSuffix(".FOB") {
    _=try assets.module(file);total+=1
  }
  let lookup=ScriptVM(try assets.module("CHARA_FILE.FOB"))
  print("Assets",assets.index.count,"Scripts",total,"Commands",try assets.commands().count)
  for id in 1...15 {
    let stage=try assets.stage(id)
    let names=try stage.roster().map{try lookup.characterPath($0).split(separator:"\\").last ?? "?"}
    try stage.run("StageInit");print(id,names.joined(separator:",")); for (group,op,a) in stage.events where (group==14 && op==0)||(group==20 && op==1) {print(String(decoding:stage.memory.dropFirst(a.last!).prefix{$0 != 0},as:UTF8.self),terminator:" ")}
    print()
    stage.events=[]
    do {for frame in 0..<640 {stage.playerX=frame*6;stage.leftEdge=max(0,stage.playerX-320);stage.rightEdge=stage.leftEdge+640;stage.events=[];try stage.run("StageMainCallback"); if [1,5].contains(id) {for e in stage.events where e.0==11 && e.1==9 && frame<4 && frame<450 {print("e",id,frame,e)} };try stage.tickWaves(); if frame%80==0 {stage.active=[]}};print("callback",stage.steps,stage.events.count,stage.events.prefix(1)); print("spawn",id,stage.spawns.count,Set(stage.spawns.map{$0.id}).sorted(),stage.events.filter{$0.0==11 && $0.1==7}.count,stage.waves.mapValues{$0.cursor})} catch {print("callback",error,stage.pc,stage.waves.mapValues{$0.cursor},stage.stack.suffix(12))}
  }
 }
}
