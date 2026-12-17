// Sound levels, camera motion, fonts, offline caption timing, project auto-save, export checks.
const picked={voice:null,music:null};

// ---- volume balance
function speechRms(buf){const{levels,peak}=loud(buf),on=levels.filter(r=>r>peak*.1);return on.length?Math.sqrt(on.reduce((a,r)=>a+r*r,0)/on.length):0}
function gainFor(buf,target){const rms=speechRms(buf);if(rms<.002)return 1;const d=buf.getChannelData(0);let top=0;for(let i=0;i<d.length;i+=3)top=Math.max(top,Math.abs(d[i]));
 return Math.min(6,target/rms,.9/top)}
// Clip sound stays quiet under the voice. The boost is capped so background hiss is not blown up.
async function clipLevel(ac,file){try{return .3*Math.min(2.5,gainFor(await ac.decodeAudioData(await file.arrayBuffer()),.14))}catch(e){return .35}}

// ---- camera
function motion(sc,i,p,t,clip,deep){let kind=sc.motion;
 if(!kind){if(deep)return{z:1.02+.03*p,dx:0,dy:0};if(clip)return{z:1,dx:0,dy:0};if(!$('moves').checked)return{z:1+.1*p,dx:0,dy:0};kind=['in','out','left','right'][i%4]}
 if(kind==='in')return{z:1+.14*p,dx:0,dy:0};
 if(kind==='out')return{z:1.14-.14*p,dx:0,dy:0};
 if(kind==='left')return{z:1.14,dx:W*.06*(1-2*p),dy:0};
 if(kind==='right')return{z:1.14,dx:W*.06*(2*p-1),dy:0};
 if(kind==='shake')return{z:1.08,dx:W*.012*Math.sin(t*41)+W*.006*Math.sin(t*67),dy:H*.008*Math.cos(t*53)};
 return{z:1,dx:0,dy:0}}

// ---- caption fonts
const DEVA='U+0900-097F,U+1CD0-1CF9,U+200C-200D,U+20A8,U+20B9,U+25CC,U+A830-A839,U+A8E0-A8FF',LATIN='U+0000-00FF,U+2000-206F,U+20AC,U+2122';
const FONTS={Mukta:['mukta',800],Baloo:['baloo-2',800],Rozha:['rozha-one',400]};
for(const [name,[file,weight]] of Object.entries(FONTS))for(const [set,range] of [['devanagari',DEVA],['latin',LATIN]])
 document.fonts.add(new FontFace('ynk'+name,'url(fonts/'+file+'-'+set+'-'+weight+'-normal.woff2)',{weight:String(weight),unicodeRange:range}));
function capFont(size){const f=FONTS[$('font').value];return (f?f[1]:800)+' '+size+'px '+(f?'ynk'+$('font').value+',':'')+'"Noto Sans Devanagari",sans-serif'}
async function loadFont(size){try{await document.fonts.load(capFont(size),'क A')}catch(e){}}

// ---- offline caption timing (Vosk, Hindi)
let engine=null;
const within=(promise,ms)=>new Promise((res,rej)=>{const t=setTimeout(()=>rej(new Error('slow')),ms);promise.then(x=>{clearTimeout(t);res(x)},e=>{clearTimeout(t);rej(e||new Error('failed'))})});
function loadEngine(){if(engine)return engine;
 engine=within((async()=>{if(!window.Vosk)await new Promise((res,rej)=>{const s=document.createElement('script');s.src='vosk.js';s.onload=res;s.onerror=rej;document.head.append(s)});
  const probe=await fetch('model.tar.gz',{method:'GET'});if(!probe.ok)throw new Error('no model');if(probe.body)probe.body.cancel();
  return Vosk.createModel('model.tar.gz',-1)})(),120000);
 engine.catch(()=>engine=null);return engine}
async function hear(buf,progress){const model=await loadEngine();
 const off=new OfflineAudioContext(1,Math.ceil(buf.duration*16000),16000),src=off.createBufferSource();src.buffer=buf;src.connect(off.destination);src.start();
 const pcm=(await off.startRendering()).getChannelData(0),rec=new model.KaldiRecognizer(16000);rec.setWords(true);
 return new Promise((res,rej)=>{const words=[];let sent=0,got=0,timer,over=false;
  const end=()=>{if(over)return;over=true;clearTimeout(timer);rec.remove();words.length?res(words):rej(new Error('nothing heard'))};
  const arm=()=>{clearTimeout(timer);timer=setTimeout(end,30000)};
  const on=m=>{got++;for(const w of (m.result&&m.result.result)||[])words.push(w);progress(Math.min(99,Math.round(got/(sent+1)*100)));got>sent?end():arm()};
  rec.on('result',on);rec.on('partialresult',on);
  for(let i=0;i<pcm.length;i+=8000){rec.acceptWaveformFloat(pcm.slice(i,i+8000),16000);sent++}
  rec.retrieveFinalResult();arm()})}
const plain=w=>w.normalize('NFD').replace(/[़‌‍]/g,'').replace(/ँ/g,'ं').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu,'');
function alike(a,b){if(a===b)return 1;const n=a.length,m=b.length;if(!n||!m)return 0;let prev=Array.from({length:m+1},(_,j)=>j);
 for(let i=1;i<=n;i++){const row=[i];for(let j=1;j<=m;j++)row[j]=Math.min(prev[j]+1,row[j-1]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1));prev=row}
 return 1-prev[m]/Math.max(n,m)}
// Gives every script word a start and end time, using the words heard in the audio.
function align(words,heard){const n=words.length,m=heard.length;if(!n||m<Math.max(2,n*.4))return null;
 const A=words.map(plain),B=heard.map(h=>plain(h.word)),wide=m+1,score=new Float32Array((n+1)*wide),from=new Uint8Array((n+1)*wide),same=new Uint8Array((n+1)*wide);
 for(let i=1;i<=n;i++){score[i*wide]=-.35*i;from[i*wide]=1}for(let j=1;j<=m;j++){score[j]=-.35*j;from[j]=2}
 for(let i=1;i<=n;i++)for(let j=1;j<=m;j++){const at=i*wide+j,sim=alike(A[i-1],B[j-1]),diag=score[at-wide-1]+(sim>=.5?2*sim-.8:-.6),up=score[at-wide]-.35,left=score[at-1]-.35;
  if(sim>=.5)same[at]=1;if(diag>=up&&diag>=left){score[at]=diag;from[at]=0}else if(up>=left){score[at]=up;from[at]=1}else{score[at]=left;from[at]=2}}
 let times=new Array(n),hits=0;
 for(let i=n,j=m;i>0&&j>0;){const at=i*wide+j;if(from[at]===0){if(same[at]){times[i-1]={s:heard[j-1].start,e:heard[j-1].end};hits++}i--;j--}else if(from[at]===1)i--;else j--}
 if(hits>=n*.3){for(let i=0;i<n;){if(times[i]){i++;continue}let k=i;while(k<n&&!times[k])k++;
   const a=i?times[i-1].e:Math.min(heard[0].start,k<n?times[k].s:heard[0].start),b=Math.max(a+.05*(k-i),k<n?times[k].s:heard[m-1].end);
   weighted(words.slice(i,k),a,b).forEach((x,x2)=>times[i+x2]=x);i=k}}
 else{ // Too few words matched. For a script in another alphabet (Hinglish) follow the rhythm of the speech,
  // but only if nearly every word was heard. Otherwise the plain estimate is safer.
  if(/[\u0900-\u097f]/.test(words.join(''))||m<n*.7)return null;
  const size=heard.map(h=>h.word.length+1),total=size.reduce((a,b)=>a+b,0);
  const at=(f,end)=>{let x=f*total,j=0;while(j<m-1&&(end?x>size[j]:x>=size[j]))x-=size[j++];return heard[j].start+(heard[j].end-heard[j].start)*Math.min(1,x/size[j])};
  const len=words.map(w=>w.length+1),sum=len.reduce((a,b)=>a+b,0);let done=0;times=len.map(l=>{const s=at(done/sum);done+=l;return{s,e:at(done/sum,true)}})}
 let last=0;for(const t of times){t.s=Math.max(t.s,last);t.e=Math.max(t.e,t.s+.05);last=t.s}
 return {times,hits}}
// Word times plus scene boundaries. Returns null when listening is not possible.
async function exactTimes(buf,parts,spans,recorded){
 if($('lang').value==='en'&&!/[ऀ-ॿ]/.test(parts.join(' ')))return null;
 try{say('Loading the offline caption model…');const heard=await hear(buf,n=>say('Listening to the voice… '+n+'%'));
  const split=parts.map(x=>x.split(/\s+/).filter(Boolean)),found=align(split.flat(),heard);if(!found)return null;
  const times=found.times;let at=0;const firsts=split.map(w=>{const x=at;at+=w.length;return x});
  if(recorded){const starts=firsts.map((x,i)=>i?Math.max(0,(times[x]?times[x].s:buf.duration)-.1):0);
   spans=starts.map((s,i)=>({s,e:i+1<starts.length?Math.max(s+.2,starts[i+1]):buf.duration}))}
  else if(spans){split.forEach((w,i)=>{const lo=spans[i].s,hi=spans[i].say||spans[i].e;for(let k=firsts[i];k<firsts[i]+w.length;k++){times[k].s=Math.min(Math.max(times[k].s,lo),hi);times[k].e=Math.min(Math.max(times[k].e,times[k].s),hi)}})}
  return {times,spans}}
 catch(e){console.log('listen: '+(e&&e.message));return null}}

// ---- export checks
const nameOf=it=>it.scene!=null?'Scene '+(it.scene+1):it.file.name;
async function blackFrames(it){const v=await openVideo(it.url,0),o=document.createElement('canvas');o.width=o.height=32;const x=o.getContext('2d',{willReadFrequently:true}),out=[];
 const length=isFinite(v.duration)?v.duration:0,start=Math.min(it.start||0,length);
 for(const f of [.02,.25,.5,.75,.97]){const at=start+(length-start)*f;const moved=within(once(v,'seeked'),4000);v.currentTime=at;try{await moved}catch(e){continue}
  x.drawImage(v,0,0,32,32);const px=x.getImageData(0,0,32,32).data;let sum=0;for(let i=0;i<px.length;i+=4)sum+=.3*px[i]+.59*px[i+1]+.11*px[i+2];if(sum/1024<12)out.push(at.toFixed(1)+'s')}
 v.removeAttribute('src');v.load();return out}
// Each problem is {text, stop}. stop = the video cannot be made correctly.
async function inspect(everything){const out=[],seen=[],add=(text,stop)=>out.push({text,stop:!!stop});
 if(!narration())add('There is no script.',true);
 if(!items.length)add('There are no photos or clips.',true);
 for(const it of items){const name=nameOf(it);
  try{const r=await look(it);
   if(Math.min(r.mw,r.mh)<700)add(name+': low resolution ('+r.mw+'×'+r.mh+')');
   if((r.mw>r.mh)!==isLong())add(name+': wrong shape, a lot will be cropped');
   if(r.light<40)add(name+': very dark');
   if(r.sharp<25)add(name+': may be blurry or plain');
   const twin=seen.find(s=>s.r.hash.filter((v,k)=>v!==r.hash[k]).length<=5&&s.r.rgb.every((v,k)=>Math.abs(v-r.rgb[k])<18));
   if(twin)add(name+': looks the same as '+twin.name);seen.push({name,r});
   if(it.clip){const black=await blackFrames(it);if(black.length)add(name+': black screen at '+black.join(', '))}}
  catch(e){add(name+': could not be opened ('+Math.round(it.file.size/1024)+' KB, '+((e&&(e.name||e.message))||'unknown error')+'). Remove it and add it again.',true)}}
 const ac=new AudioContext(),sound=async f=>ac.decodeAudioData(await f.arrayBuffer());
 if(picked.voice)try{const b=await sound(picked.voice);if(loud(b).peak<.02)add('Your recording is almost silent.',true);else if(!isLong()&&b.duration>180)add('The voice is '+Math.round(b.duration)+' seconds. Over 180 it is not a Short.')}catch(e){add('Your recording could not be opened.',true)}
 if(picked.music)try{if(loud(await sound(picked.music)).peak<.005)add('The music file is silent.')}catch(e){add('The music file could not be opened.',true)}
 if(everything)for(const it of items.filter(x=>x.clip))try{if(loud(await sound(it.file)).peak<.005)throw 0}catch(e){add(nameOf(it)+': clip has no sound (your narration still plays)')}
 ac.close();
 const d=beatsNow();if(d&&items.some(x=>x.scene!=null))d.beats.forEach((b,i)=>{if(!items.some(x=>x.scene===i))add('Scene '+(i+1)+': no visual')});
 return out}
let seenProblems='';
const report=list=>list.map(x=>(x.stop?'⛔ ':'⚠️ ')+x.text).join('\n');
async function preflight(force){say('Checking before export…');const found=await inspect(false),text=report(found);$('pre').textContent=text;
 if(found.some(x=>x.stop)){say('Fix the ⛔ problems below first.');return false}
 if(found.length&&!force&&text!==seenProblems){seenProblems=text;say('Check the warnings below. Tap Make video again to continue anyway.');return false}
 return true}
async function runCheck(button,box){if(busy)return;button.disabled=true;box.textContent='Checking…';const found=await inspect(true);box.textContent=found.length?report(found):'No problems found.';button.disabled=false}
$('qa').onclick=()=>runCheck($('qa'),$('qc'));
$('pc').onclick=()=>runCheck($('pc'),$('pre'));

// ---- files chosen on the phone
// Android copies them into the app first; reading them straight from the gallery fails on some phones.
let lastInput=null;
document.addEventListener('click',e=>{if(e.target&&e.target.type==='file')lastInput=e.target},true);
const pickNote=text=>{for(const id of ['bm','vpm'])$(id).textContent=text};
window.onPicking=n=>pickNote('Reading '+n+' file(s)…');
window.onPicked=async(list,asked)=>{const input=lastInput;if(!input)return;const data=new DataTransfer();let bad=asked-list.length;
 for(let i=0;i<list.length;i++){const x=list[i];pickNote('Reading file '+(i+1)+' of '+list.length+'…');
  try{const r=await fetch(x.url);if(!r.ok)throw 0;const b=await r.blob();if(!b.size)throw 0;data.items.add(new File([b],x.name,{type:x.type,lastModified:x.time||Date.now()+i}))}catch(e){bad++}}
 const note=bad?bad+' file(s) could not be read from the phone.':'';
 pickNote('');
 if(data.files.length){input.files=data.files;input.dispatchEvent(new Event('change'))}
 if(note)pickNote(note)};

// ---- project auto-save
const database=new Promise((res,rej)=>{const r=indexedDB.open('ynk',1);r.onupgradeneeded=()=>r.result.createObjectStore('p');r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error)});
database.catch(()=>{});
async function idb(mode,act){const db=await database;return new Promise((res,rej)=>{const tx=db.transaction('p',mode),r=act(tx.objectStore('p'));tx.oncomplete=()=>res(r&&r.result);tx.onerror=tx.onabort=()=>rej(tx.error)})}
const keys=new WeakMap();let restored=false,saving=Promise.resolve(),later=0;
async function keep(file){let key=keys.get(file);if(!key){key='f'+Date.now()+Math.random().toString(36).slice(2,8);await idb('readwrite',s=>s.put(file,key));keys.set(file,key)}return{key,name:file.name,type:file.type}}
async function writeProject(){const list_=[];for(const it of items)list_.push({...await keep(it.file),scene:it.scene,start:it.start});
 const project={items:list_,voice:picked.voice?await keep(picked.voice):null,music:picked.music?await keep(picked.music):null};
 await idb('readwrite',s=>s.put(project,'project'));
 const used_=new Set(['project',...list_.map(x=>x.key),project.voice&&project.voice.key,project.music&&project.music.key]);
 for(const k of (window.snapKeys?await snapKeys():[]))used_.add(k);
 for(const k of await idb('readonly',s=>s.getAllKeys()))if(!used_.has(k)&&!String(k).startsWith('demo_')&&!String(k).startsWith('proj_'))await idb('readwrite',s=>s.delete(k))}
function saveProject(){if(!restored)return;clearTimeout(later);later=setTimeout(()=>{saving=saving.then(writeProject).catch(e=>{console.log('save: '+(e&&e.message));$('bm').textContent='Could not auto-save the files. Check free space.'})},400)}
function showPicked(){$('vn').textContent=picked.voice?'Recording: '+picked.voice.name:'';$('mn').textContent=picked.music?'Music: '+picked.music.name:'';$('vx').hidden=!picked.voice;$('mx').hidden=!picked.music}
for(const [input,kind,remove] of [['voice','voice','vx'],['music','music','mx']]){
 $(input).onchange=()=>{const f=$(input).files[0];if(f&&!busy){picked[kind]=f;showPicked();saveProject()}};
 $(remove).onclick=()=>{if(busy)return;picked[kind]=null;$(input).value='';showPicked();saveProject()}}
const drawList=list;list=()=>{drawList();saveProject()};
async function restore(){try{const project=await idb('readonly',s=>s.get('project'));if(project){
   const back_=async x=>{if(!x)return null;const b=await idb('readonly',s=>s.get(x.key));if(!b)return null;const f=new File([b],x.name,{type:x.type});keys.set(f,x.key);return f};
   const loaded=[];for(const x of project.items){const f=await back_(x);if(f)loaded.push({file:f,url:URL.createObjectURL(f),clip:isClip(f),start:x.start||0,scene:x.scene})}
   if(!items.length)items=loaded;picked.voice=picked.voice||await back_(project.voice);picked.music=picked.music||await back_(project.music)}}
 catch(e){console.log('restore: '+(e&&e.message))}
 restored=true;showPicked();drawList();renderScenes()}
$('newp').onclick=()=>{if(busy||!confirm('Clear the current script, photos, clips and audio? Saved videos stay.'))return;
 for(const it of items)URL.revokeObjectURL(it.url);items=[];picked.voice=picked.music=null;for(const id of ['voice','music','atopic','topic','hook','tt','script'])$(id).value='';
 $('script').oninput();$('pre').textContent=$('qc').textContent='';seenProblems='';saveUi();showPicked();list();renderScenes()};

// ---- style demo images
let demoUrl='';
const demoKey=()=>'demo_'+$('vstyle').value;
async function showDemo(){const key=demoKey();$('sdesc').textContent='Look: '+styleText();$('dm').textContent='';let b=null;
 try{b=await idb('readonly',s=>s.get(key))}catch(e){}
 if(key!==demoKey())return;
 if(demoUrl)URL.revokeObjectURL(demoUrl);demoUrl=b?URL.createObjectURL(b):'';
 $('demo').src=demoUrl||'demo/'+$('vstyle').value+'.jpg';$('demo').hidden=false;$('dx').hidden=!b;if(window.onDemo)onDemo(key,b)}
function showStory(){const id=$('story').value;if(id)$('sdemo').src='demo/f_'+id+'.jpg';else $('sdemo').removeAttribute('src');$('sdemo').hidden=!id}
$('df').onchange=async()=>{const f=$('df').files[0];if(!f)return;const key=demoKey();
 try{const im=await createImageBitmap(f),k=Math.min(1,480/Math.max(im.width,im.height)),o=document.createElement('canvas');o.width=Math.round(im.width*k);o.height=Math.round(im.height*k);o.getContext('2d').drawImage(im,0,0,o.width,o.height);
  const b=await new Promise(r=>o.toBlob(r,'image/jpeg',.85));await idb('readwrite',s=>s.put(b,key));await showDemo()}
 catch(e){$('dm').textContent='Could not save this image ('+((e&&(e.name||e.message))||'unknown error')+').'}
 $('df').value=''};
$('dx').onclick=async()=>{try{await idb('readwrite',s=>s.delete(demoKey()))}catch(e){}showDemo()};
$('sp').onclick=()=>{$('dm').textContent=App.copy('Art style: '+styleText()+'. One sample picture: an old village house at night and a person holding a lantern. '+(isLong()?'Horizontal 16:9':'Vertical 9:16')+'.'+noText())?'Sample prompt copied.':'Copy failed.'};
$('vstyle').addEventListener('change',showDemo);$('story').addEventListener('change',showStory);

// ---- remember the settings
const UI=['vtype','story','vstyle','atopic','topic','rate','pitch','pause','trim','hook','q','size','color','trans','look','hookon','moves','depth','sfx','duck','snd','loop','outro','hl','cont','listen','balance','mvol','font','offset'];
const showOffset=()=>$('ov').textContent=(+$('offset').value>0?'+':'')+(+$('offset').value).toFixed(2)+' s';
function saveUi(){try{localStorage.setItem('ui',JSON.stringify(Object.fromEntries(UI.map(id=>[id,isBox(id)?$(id).checked:$(id).value]))))}catch(e){}}
try{for(const [id,v] of Object.entries(JSON.parse(localStorage.getItem('ui'))||{}))if(UI.includes(id)){if(isBox(id))$(id).checked=v;else $(id).value=v}}catch(e){}
for(const id of UI){$(id).addEventListener('input',saveUi);$(id).addEventListener('change',saveUi)}
$('preset').addEventListener('change',saveUi);
$('offset').addEventListener('input',showOffset);showOffset();layout();showDemo();showStory();
restore();
