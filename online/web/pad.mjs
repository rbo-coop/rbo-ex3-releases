// Shared by browser input and Node's integration test driver.
const newer = (a,b) => ((a-b)>>>0)>0 && ((a-b)>>>0)<0x80000000;
export class Sender {
  constructor(epoch) { this.reset(epoch); }
  reset(epoch) {
    if (!(epoch>>>0) || (epoch>>>0)!==epoch || epoch===this.epoch) throw Error("epoch");
    this.epoch=epoch;
    this.seq=this.id=this.held=0;
    this.edges=[];
  }
  set(held) {
    if (!Number.isInteger(held) || held<0 || held>255) throw Error("invalid gameplay mask");
    for(let bit=1;bit<=128;bit*=2) if((this.held^held)&bit) {
      this.id=(this.id+1)>>>0;
      this.edges.push([this.id,bit,Number(Boolean(held&bit))]);
      if(this.edges.length>8)this.edges.shift();
    }
    this.held=held;
  }
  ack(epoch,id) {
    if(epoch===this.epoch && !newer(id,this.id))
      this.edges=this.edges.filter(([n])=>newer(n,id));
  }
  packet(now=performance.now()) {
    const v=new DataView(new ArrayBuffer(16+8*this.edges.length));
    this.seq=(this.seq+1)>>>0;
    v.setUint8(0,1); v.setUint8(1,this.edges.length); v.setUint16(2,this.held);
    v.setUint32(4,this.epoch); v.setUint32(8,this.seq); v.setUint32(12,now);
    this.edges.forEach(([id,bit,down],i)=>{
      const offset=16+i*8;
      v.setUint32(offset,id); v.setUint16(offset+4,bit); v.setUint8(offset+6,down);
    });
    return v.buffer;
  }
}
