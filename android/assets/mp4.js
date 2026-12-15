// Chrome records MP4 in small pieces without a total length, so some Gallery apps show only the first piece (about 3 seconds).
// fixMp4() joins the pieces into a normal MP4 with the full length. The picture and sound data itself is not changed.
(function(g){
const CONT=new Set(['moov','trak','mdia','minf','stbl','mvex','dinf','edts','moof','traf']);
const enc=s=>new Uint8Array([...s].map(c=>c.charCodeAt(0)));
const cat=list=>{let n=0;for(const x of list)n+=x.length;const o=new Uint8Array(n);let p=0;for(const x of list){o.set(x,p);p+=x.length}return o};
const be=(n,bytes)=>{const o=new Uint8Array(bytes);if(n<0)n+=Math.pow(2,8*bytes);for(let i=bytes-1;i>=0;i--){o[i]=n%256;n=Math.floor(n/256)}return o};
const box=(type,...parts)=>{const body=cat(parts);return cat([be(body.length+8,4),enc(type),body])};
const full=(type,ver,flags,...parts)=>box(type,be(ver,1),be(flags,3),...parts);
const list32=a=>{const o=new Uint8Array(a.length*4),v=new DataView(o.buffer);for(let i=0;i<a.length;i++)v.setUint32(i*4,a[i]>>>0);return o};
const dvOf=b=>new DataView(b.buffer,b.byteOffset,b.byteLength);
const str=(b,i)=>String.fromCharCode(b[i],b[i+1],b[i+2],b[i+3]);
const u64=(v,i)=>v.getUint32(i)*4294967296+v.getUint32(i+4);
function tree(buf,s,e){const v=dvOf(buf),out=[];let i=s;
 while(i+8<=e){let sz=v.getUint32(i),hdr=8;const type=str(buf,i+4);if(sz===1){sz=u64(v,i+8);hdr=16}else if(sz===0)sz=e-i;
  if(sz<hdr||i+sz>e)throw new Error('bad box');out.push(CONT.has(type)?{type,kids:tree(buf,i+hdr,i+sz)}:{type,body:buf.slice(i+hdr,i+sz)});i+=sz}
 return out}
const ser=n=>n.kids?box(n.type,...n.kids.map(ser)):box(n.type,n.body);
const kid=(n,t)=>(n.kids||[]).find(x=>x.type===t);
const setBig=(v,i,n)=>{v.setUint32(i,Math.floor(n/4294967296));v.setUint32(i+4,n%4294967296)};
const rle=(a)=>{const out=[];for(const x of a){const l=out[out.length-1];if(l&&l[0]===x)l[1]++;else out.push([x,1])}return out};

async function fixMp4(blob){
 if(!blob||!/mp4/.test(blob.type||''))return null;
 const size=blob.size,read=async(a,b)=>new Uint8Array(await blob.slice(a,b).arrayBuffer());
 let moov=null,i=0,moofs=[];
 while(i+8<=size){const h=await read(i,Math.min(i+16,size)),v=dvOf(h);let sz=v.getUint32(0),hdr=8;const type=str(h,4);
  if(sz===1){sz=u64(v,8);hdr=16}else if(sz===0)sz=size-i;
  if(sz<hdr)throw new Error('bad box');
  if(type==='moov')moov=tree(await read(i,i+sz),8,sz);
  else if(type==='moof')moofs.push({at:i,buf:await read(i,i+sz)});
  i+=sz}
 if(!moov||!moofs.length)return null;
 const mv=kid({kids:moov},'moov');const top=moov;
 const mvhd=top.find(x=>x.type==='mvhd'),mvex=top.find(x=>x.type==='mvex');
 if(!mvhd||!mvex)return null;
 const tracks=new Map(),order=[];
 for(const t of top.filter(x=>x.type==='trak')){const tkhd=kid(t,'tkhd'),mdhd=kid(kid(t,'mdia'),'mdhd'),th=dvOf(tkhd.body),md=dvOf(mdhd.body);
  const id=th.getUint32(tkhd.body[0]===1?20:12),ts=md.getUint32(mdhd.body[0]===1?20:12);
  const tr={id,ts,node:t,dur:[],size:[],cts:[],sync:[],chunks:[],start:null,hasCts:false,trex:{d:0,s:0,f:0}};tracks.set(id,tr);order.push(tr)}
 for(const x of mvex.kids.filter(k=>k.type==='trex')){const v=dvOf(x.body),tr=tracks.get(v.getUint32(4));if(tr)tr.trex={d:v.getUint32(12),s:v.getUint32(16),f:v.getUint32(20)}}
 const runs=[];
 for(const m of moofs){let prevEnd=m.at;
  const kids=tree(m.buf,8,m.buf.length);
  for(const traf of kids.filter(k=>k.type==='traf')){
   const tfhd=kid(traf,'tfhd'),fv=dvOf(tfhd.body),fl=fv.getUint32(0)&0xffffff,tr=tracks.get(fv.getUint32(4));if(!tr)continue;
   let p=8,base=null,dd=tr.trex.d,ds=tr.trex.s,df=tr.trex.f;
   if(fl&1){base=u64(fv,p);p+=8}if(fl&2)p+=4;if(fl&8){dd=fv.getUint32(p);p+=4}if(fl&0x10){ds=fv.getUint32(p);p+=4}if(fl&0x20){df=fv.getUint32(p);p+=4}
   if(base===null)base=(fl&0x20000)?m.at:prevEnd;
   const tfdt=kid(traf,'tfdt');if(tfdt&&tr.start===null){const tv=dvOf(tfdt.body);tr.start=tfdt.body[0]===1?u64(tv,4):tv.getUint32(4)}
   let next=base;
   for(const trun of traf.kids.filter(k=>k.type==='trun')){const v=dvOf(trun.body),ver=trun.body[0],f=v.getUint32(0)&0xffffff,n=v.getUint32(4);let q=8,off=next,first=null;
    if(f&1){off=base+v.getInt32(q);q+=4}if(f&4){first=v.getUint32(q);q+=4}
    const run={track:tr,start:off,bytes:0,count:n};
    for(let k=0;k<n;k++){const d=(f&0x100)?v.getUint32(q+=0):dd;if(f&0x100)q+=4;const s=(f&0x200)?v.getUint32(q):ds;if(f&0x200)q+=4;
     let fg=(f&0x400)?v.getUint32(q):df;if(f&0x400)q+=4;if(k===0&&first!==null)fg=first;
     let c=0;if(f&0x800){c=ver===1?v.getInt32(q):v.getUint32(q);q+=4;if(c)tr.hasCts=true}
     tr.dur.push(d);tr.size.push(s);tr.cts.push(c);if(!(fg&0x10000))tr.sync.push(tr.size.length);run.bytes+=s}
    next=off+run.bytes;runs.push(run)}
   prevEnd=next}}
 if(!runs.length)return null;
 for(const r of runs)if(r.start<0||r.start+r.bytes>size)throw new Error('bad data');
 const mdatLen=runs.reduce((a,r)=>a+r.bytes,0);if(mdatLen+8>4294967295)return null;
 // each run becomes one chunk, in file order
 let at=0;for(const r of runs){r.at=at;r.track.chunks.push({n:r.count,at});at+=r.bytes}
 const ftyp=box('ftyp',enc('isom'),be(512,4),enc('isom'),enc('iso2'),enc('avc1'),enc('mp41'));
 let movieMs=0;
 const build=base=>{const traks=[];movieMs=0;
  for(const tr of order){
   const total=tr.dur.reduce((a,b)=>a+b,0),startMs=Math.round((tr.start||0)/tr.ts*1000),durMs=Math.round(total/tr.ts*1000);movieMs=Math.max(movieMs,startMs+durMs);
   const copy=JSON.parse(JSON.stringify({}));void copy;
   const t=cloneNode(tr.node),mdia=kid(t,'mdia'),minf=kid(mdia,'minf'),stbl=kid(minf,'stbl'),stsd=kid(stbl,'stsd');
   const kids=[stsd,{type:'stts',body:rawOf(full('stts',0,0,be(rle(tr.dur).length,4),list32(rle(tr.dur).map(x=>[x[1],x[0]]).flat())))}];
   if(tr.sync.length&&tr.sync.length<tr.size.length)kids.push({type:'stss',body:rawOf(full('stss',0,0,be(tr.sync.length,4),list32(tr.sync)))});
   if(tr.hasCts){const neg=tr.cts.some(c=>c<0),e=rle(tr.cts);kids.push({type:'ctts',body:rawOf(full('ctts',neg?1:0,0,be(e.length,4),list32(e.map(x=>[x[1],x[0]]).flat())))})}
   const spc=rle(tr.chunks.map(c=>c.n)),sc=[];let first=1;for(const [n,k] of spc){sc.push(first,n,1);first+=k}
   kids.push({type:'stsc',body:rawOf(full('stsc',0,0,be(spc.length,4),list32(sc)))});
   kids.push({type:'stsz',body:rawOf(full('stsz',0,0,be(0,4),be(tr.size.length,4),list32(tr.size)))});
   kids.push({type:'stco',body:rawOf(full('stco',0,0,be(tr.chunks.length,4),list32(tr.chunks.map(c=>base+c.at))))});
   stbl.kids=kids;
   const mdhd=kid(mdia,'mdhd'),mv2=dvOf(mdhd.body);if(mdhd.body[0]===1)setBig(mv2,24,total);else mv2.setUint32(16,total);
   const tkhd=kid(t,'tkhd'),tv=dvOf(tkhd.body);if(tkhd.body[0]===1)setBig(tv,28,startMs+durMs);else tv.setUint32(20,startMs+durMs);
   t.kids=t.kids.filter(x=>x.type!=='edts');
   if(startMs>0){const at2=t.kids.indexOf(tkhd)+1,e=[startMs,-1,durMs,0].map((x,k)=>k%2?be(x,4):be(x,4));
    t.kids.splice(at2,0,{type:'edts',kids:[{type:'elst',body:rawOf(full('elst',0,0,be(2,4),be(startMs,4),be(-1,4),be(1,2),be(0,2),be(durMs,4),be(0,4),be(1,2),be(0,2)))}]});void e}
   traks.push(t)}
  const m=cloneNode(mvhd),mvv=dvOf(m.body);if(m.body[0]===1){mvv.setUint32(20,1000);setBig(mvv,24,movieMs)}else{mvv.setUint32(12,1000);mvv.setUint32(16,movieMs)}
  return box('moov',ser(m),...traks.map(ser))};
 const sizeOnly=build(0).length,base=ftyp.length+sizeOnly+8,moovBytes=build(base);
 if(moovBytes.length!==sizeOnly)throw new Error('size changed');
 const parts=[ftyp,moovBytes,be(mdatLen+8,4),enc('mdat')];
 for(const r of runs)parts.push(blob.slice(r.start,r.start+r.bytes));
 return {blob:new Blob(parts,{type:'video/mp4'}),seconds:movieMs/1000}}
const cloneNode=n=>n.kids?{type:n.type,kids:n.kids.map(cloneNode)}:{type:n.type,body:n.body.slice()};
// box() output is size+type+body; the tree stores only the body
const rawOf=b=>b.subarray(8);
g.fixMp4=fixMp4;
})(typeof window!=='undefined'?window:globalThis);
