// Screens: step bar, home, style gallery, scene status, make checklist and the bottom button.
const SVG=(path,size,stroke)=>'<svg width="'+(size||20)+'" height="'+(size||20)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+(stroke||2)+'" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+path+'</svg>';
const I_CHECK='<path d="M5 12.5l4.5 4.5L19 7.5"/>',I_BANG='<path d="M12 6v8M12 18h.01"/>',I_PLUS='<path d="M12 5v14M5 12h14"/>';
const STEPS={quick:[1,'Idea'],script:[2,'Script'],style:[3,'Style'],visuals:[4,'Scenes'],make:[5,'Make']};
const TITLES={home:'YNK Studio',quick:'New idea',script:'Script',style:'Visual style',visuals:'Scenes',make:'Ready to make',thumb:'Thumbnail',history:'My videos',projects:'My projects'};
const styleName=()=>(STYLE_GROUPS.flatMap(x=>x[1]).find(x=>x[0]===$('vstyle').value)||STYLE_GROUPS[0][1][0])[1];
const sceneCount=()=>{const d=beatsNow();if(!d)return{d:null,n:items.length,got:items.length};return{d,n:d.beats.length,got:d.beats.filter((b,i)=>items.some(x=>x.scene===i)).length}};
let sayText='',lastSig='',lastChk='';
const itemSig=()=>items.map(x=>(x.scene==null?'-':x.scene)+x.file.name+x.file.size).join('|');

// ---- style gallery
const GROUPS=[['all','All'],['Realistic','Real'],['Cartoon & illustration','Cartoon'],['3D & animation','3D'],['Horror & mystery','Horror'],['Motion graphics','Motion'],['Artistic','Art']];
let chip='all';
function buildGallery(){const chips=$('chips'),gal=$('gal');
 for(const [key,label] of GROUPS){const b=document.createElement('button');b.type='button';b.className='chip';b.textContent=label;b.dataset.key=key;b.onclick=()=>{chip=key;paintGallery()};chips.append(b)}
 for(const [group,list] of STYLE_GROUPS)for(const [id,name] of list){const b=document.createElement('button');b.type='button';b.className='tile';b.dataset.id=id;b.dataset.g=group;
  const im=document.createElement('span');im.className='im';const img=document.createElement('img');img.loading='lazy';img.alt='';img.src='demo/'+id+'.jpg';
  const ck=document.createElement('span');ck.className='ck';ck.innerHTML=SVG(I_CHECK,14,3);im.append(img,ck);
  const nm=document.createElement('span');nm.className='nm';nm.textContent=name;b.append(im,nm);
  b.onclick=()=>{$('vstyle').value=id;$('vstyle').dispatchEvent(new Event('change'));paintGallery()};gal.append(b)}}
function paintGallery(){const cur=$('vstyle').value;
 for(const b of $('chips').children){b.classList.toggle('on',b.dataset.key===chip);b.setAttribute('aria-pressed',b.dataset.key===chip)}
 for(const t of $('gal').children){t.hidden=chip!=='all'&&t.dataset.g!==GROUPS.find(x=>x[0]===chip)[0];t.classList.toggle('on',t.dataset.id===cur);t.setAttribute('aria-pressed',t.dataset.id===cur)}
 $('pname').textContent=$('gsname').textContent=styleName()}
// Called by showDemo(): a style has its own picture or went back to the built-in one.
const tileUrl={};
window.onDemo=(key,blob)=>{const id=key.slice(5),t=$('gal').querySelector('[data-id="'+id+'"] img');if(tileUrl[id])URL.revokeObjectURL(tileUrl[id]);tileUrl[id]=blob?URL.createObjectURL(blob):'';if(t)t.src=tileUrl[id]||'demo/'+id+'.jpg';paintGallery()};
async function customDemos(){try{for(const k of await idb('readonly',s=>s.getAllKeys())){if(!String(k).startsWith('demo_'))continue;const b=await idb('readonly',s=>s.get(k));if(b)onDemo(k,b)}}catch(e){}}

// ---- screens
function onPage(to){const home=to==='home',st=STEPS[to];
 $('back').hidden=home;$('logo').hidden=!home;$('gear').hidden=!home;
 $('ptitle').textContent=to==='quick'&&remake?'Viral remake':TITLES[to]||'YNK Studio';
 $('steps').hidden=!st;
 if(st){$('stn').textContent='Step '+st[0]+' of 5';$('stl').textContent=st[1];[...$('steps').querySelectorAll('.seg i')].forEach((x,i)=>x.classList.toggle('on',i<st[0]))}
 $('viralbox').hidden=!(to==='quick'&&remake);$('atopic').placeholder=remake?'Topic of the viral video (optional)':'Topic, e.g. Kuldhara village';
 if(to==='make')sayText='';
 $('bar').hidden=!(NEXT[to]||to==='make');$('app').classList.toggle('hasbar',!$('bar').hidden);
 if(to==='style')paintGallery();
 if(to==='home')savedCount();
 lastChk='';tick()}
window.onPage=onPage;
window.onSay=t=>{sayText=t||'';tick()};
window.onScenes=()=>{lastSig=itemSig();tick()};
function savedCount(){let n=0;try{n=JSON.parse(App.history()).length}catch(e){}$('hcount').textContent=n?n+(n>1?' videos':' video'):'None yet'}

// ---- checklist
function checkRows(){const {d,n,got}=sceneCount(),text=narration(),words=text.split(/\s+/).filter(Boolean).length,rows=[];
 rows.push(text?{ok:1,t:'Script',s:(d?n+' scenes, ':'')+'about '+Math.max(5,Math.round(words/2.25))+' seconds'}:{t:'Script',s:'Write or paste your script',a:'Fix',go:'script'});
 rows.push(!items.length?{t:'Visuals',s:'No pictures or clips yet',a:'Fix',go:'visuals'}:d&&got<n?{t:'Visuals',s:(n-got)+(n-got>1?' scenes are':' scene is')+' still empty',a:'Fix',go:'visuals'}:{ok:1,t:'Visuals',s:d?got+' of '+n+' scenes have a visual':items.length+' photos or clips'});
 rows.push(picked.voice?{ok:1,t:'Voice',s:'Your recording: '+picked.voice.name,a:'Change',go:'voice'}:{ok:1,t:'Voice',s:'Free phone Hindi voice',a:'Change',go:'voice'});
 rows.push({ok:1,t:'Captions',s:'Hindi captions on, font '+($('font').selectedOptions[0].textContent.split(' ')[0]),a:'Change',go:'adv'});
 rows.push({ok:1,t:'Branding',s:($('mark').files.length?'Your watermark':'Channel logo')+($('outro').checked?' and 6 second outro on':', outro off'),a:'Change',go:'adv'});
 return rows}
function paintChecklist(){const rows=checkRows(),html=rows.map((r,i)=>'<div class="crow"><span class="cdot '+(r.ok?'ok':'warn')+'">'+SVG(r.ok?I_CHECK:I_BANG,16,3)+'</span><span class="t"><b>'+r.t+'</b><span>'+r.s.replace(/</g,'&lt;')+'</span></span>'+(r.a?'<button type="button" data-i="'+i+'">'+r.a+'</button>':'')+'</div>').join('');
 if(html!==lastChk){lastChk=html;$('chk').innerHTML=html;$('chk').querySelectorAll('button').forEach(b=>b.onclick=()=>{const r=rows[+b.dataset.i];if(r.go==='voice'||r.go==='adv'){const box=$(r.go==='voice'?'vbox':'adv');box.open=true;box.scrollIntoView({block:'start'})}else go(r.go)})}
 return rows.filter(r=>!r.ok).length}
function paintSummary(){const {d,n}=sceneCount(),first=items.find(x=>!x.clip);
 $('mst').textContent=(d&&(d.title||d.yt_title))||$('atopic').value.trim()||$('topic').value.trim()||'Your video';
 $('msm').textContent=(isLong()?'Long 16:9':'Short 9:16')+' · '+styleName()+({video:' · Video clips',mix:' · Mixed'}[vtype()]||'')+(narration()?' · about '+Math.max(5,Math.round(narration().split(/\s+/).filter(Boolean).length/2.25))+' s':'');
 const src=first?first.url:'demo/'+$('vstyle').value+'.jpg';if($('msimg').getAttribute('src')!==src)$('msimg').src=src}

// ---- home
function paintHome(){if(window.paintProjects)paintProjects();const {d,n,got}=sceneCount(),has=d||items.length;$('curwrap').hidden=!has;if(!has)return;
 $('curt').textContent=(d&&(d.title||d.yt_title))||$('atopic').value.trim()||$('topic').value.trim()||'Current project';
 $('curm').textContent=(isLong()?'Long':'Short')+' · '+styleName()+(d?' · '+got+' of '+n+' scenes':' · '+items.length+' clips');
 $('curp').style.width=(n?Math.min(100,got/n*100):0)+'%';
 const first=items.find(x=>!x.clip),src=first?first.url:'demo/'+$('vstyle').value+'.jpg';if($('curimg').getAttribute('src')!==src)$('curimg').src=src}
$('cur').onclick=()=>{const {d,n,got}=sceneCount();go(!d?'script':got>=n?'make':'visuals')};

// ---- scenes summary and the bottom bar
function paintVisuals(){const {d,n,got}=sceneCount();
 $('vcount').textContent=d?got+' of '+n+' scenes ready':'No scenes yet';$('vstat').textContent=d?styleName()+' · '+(isLong()?'Long':'Short'):'';$('vfill').style.width=(d&&n?got/n*100:0)+'%';return d&&got<n?n-got:0}
function tick(){
 if(page==='visuals'&&itemSig()!==lastSig&&!busy)renderScenes();
 let note='',tone='';
 if(page==='home')paintHome();
 if(page==='visuals'){const missing=paintVisuals();if(missing){note=missing+(missing>1?' scenes still need':' scene still needs')+' a visual';tone='warn'}}
 if(page==='make'){paintSummary();const bad=paintChecklist();note=sayText||(bad?bad+(bad>1?' things need':' thing needs')+' attention':'Everything looks ready');tone=sayText?'':bad?'warn':'ok'}
 const next=NEXT[page];$('bgo').textContent=page==='make'?(doneId!=null?'Share video':'Make video'):next?next[1]:'Next';$('bgo').disabled=!!busy;
 $('bst').textContent=note;$('bst').className=tone;}
let doneId=null;
window.onSaved=()=>{let all=[];try{all=JSON.parse(App.history())}catch(e){}
 const last=all.sort((x,y)=>y.date-x.date)[0];if(!last||last.id==null)return;doneId=last.id;$('done').hidden=false;setTimeout(()=>$('done').scrollIntoView({block:'center',behavior:'smooth'}),150);tick()};
const clearDone=()=>{doneId=null;$('done').hidden=true;tick()};
window.onMakeStart=clearDone;
$('dwatch').onclick=()=>{if(doneId!=null)App.viewVideo(doneId)};
$('dshare').onclick=()=>{if(doneId!=null)App.shareVideo(doneId)};
$('dall').onclick=()=>go('history');$('dagain').onclick=clearDone;
$('bgo').onclick=()=>{if(busy)return;if(page==='make'){if(doneId!=null)App.shareVideo(doneId);else $('make').click()}else if(NEXT[page])go(NEXT[page][0])};
setInterval(()=>{if(!document.hidden)tick()},900);

// ---- buttons that open screens
$('gostyle').onclick=()=>go('style');
$('gear').onclick=()=>{go('quick');$('keys').open=true;$('keys').scrollIntoView({block:'start'})};

$('keys').open=!$('gkey').value.trim();
buildGallery();paintGallery();customDemos();savedCount();tick();

// ---- Flow ZIP: reads the downloaded project zip and puts every picture on its scene by the number in its file name.
async function zipEntries(file){
 const tailLen=Math.min(file.size,66000),tail=new DataView(await file.slice(file.size-tailLen).arrayBuffer());
 let e=-1;for(let i=tailLen-22;i>=0;i--)if(tail.getUint32(i,true)===0x06054b50){e=i;break}
 if(e<0)throw new Error('This is not a ZIP file.');
 const count=tail.getUint16(e+10,true),size=tail.getUint32(e+12,true),off=tail.getUint32(e+16,true);
 if(count===0xffff||off===0xffffffff)throw new Error('This ZIP is too big. Download fewer images.');
 const dir=new DataView(await file.slice(off,off+size).arrayBuffer()),list=[];let p=0;
 for(let k=0;k<count&&p+46<=size;k++){if(dir.getUint32(p,true)!==0x02014b50)break;
  const nl=dir.getUint16(p+28,true),el=dir.getUint16(p+30,true),cl=dir.getUint16(p+32,true);
  list.push({name:new TextDecoder().decode(new Uint8Array(dir.buffer,p+46,nl)),method:dir.getUint16(p+10,true),time:dir.getUint16(p+12,true),date:dir.getUint16(p+14,true),csize:dir.getUint32(p+20,true),lho:dir.getUint32(p+42,true)});
  p+=46+nl+el+cl}
 return list}
async function zipRead(file,e){const h=new DataView(await file.slice(e.lho,e.lho+30).arrayBuffer()),at=e.lho+30+h.getUint16(26,true)+h.getUint16(28,true),raw=file.slice(at,at+e.csize);
 if(e.method===0)return raw;if(e.method!==8)throw new Error('This ZIP uses a compression the app cannot read.');
 if(!window.DecompressionStream)throw new Error('Please update Android System WebView from the Play Store.');
 return new Response(raw.stream().pipeThrough(new DecompressionStream('deflate-raw'))).blob()}
const MEDIA=/\.(png|jpe?g|webp|gif|mp4|webm|mov|m4v)$/i,TYPES={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',gif:'image/gif',mp4:'video/mp4',webm:'video/webm',mov:'video/quicktime',m4v:'video/mp4'};
const sceneNo=n=>{const m=n.match(/scene\D{0,3}(\d{1,3})(?!\d)/i)||n.match(/(?:^|\D)(\d{1,3})(?!\d)/);return m?+m[1]:null};
$('zip').onchange=async()=>{const file=$('zip').files[0];$('zip').value='';if(!file||busy)return;
 const say2=t=>$('bm').textContent=t;say2('Reading the ZIP…');
 try{
  const all=(await zipEntries(file)).filter(e=>MEDIA.test(e.name)&&!/(^|\/)(__MACOSX|\._)/.test(e.name)).map(e=>({...e,base:e.name.split('/').pop(),when:new Date(1980+(e.date>>9),((e.date>>5)&15)-1,e.date&31,e.time>>11,(e.time>>5)&63,(e.time&31)*2).getTime()}));
  if(!all.length)throw new Error('No pictures or clips found in this ZIP.');
  const d=beatsNow(),n=d?d.beats.length:0,named=all.every(e=>sceneNo(e.base)!==null);
  let chosen,extra=0;
  if(named){const by=new Map();for(const e of all.sort((x,y)=>x.base.length-y.base.length||x.base.localeCompare(y.base,undefined,{numeric:true}))){const k=sceneNo(e.base);if(!by.has(k))by.set(k,e);else extra++}
   chosen=[...by.entries()].sort((x,y)=>x[0]-y[0]).map(([k,e])=>({e,scene:k-1}));
   if(chosen[0].scene<0)for(const x of chosen)x.scene++}
  else{all.sort((x,y)=>x.when-y.when||x.base.localeCompare(y.base,undefined,{numeric:true}));chosen=all.map((e,i)=>({e,scene:all.length<=n?i:undefined}))}
  const made=[];let k=0;
  for(const x of chosen){k++;say2('Opening picture '+k+' of '+chosen.length+'…');const blob=await zipRead(file,x.e),ext=x.e.base.split('.').pop().toLowerCase();
   made.push({file:new File([blob],x.e.base,{type:TYPES[ext]||blob.type}),scene:x.scene!=null&&x.scene>=0&&(!n||x.scene<n)?x.scene:undefined})}
  for(const it of items)URL.revokeObjectURL(it.url);
  items=made.map(m=>({file:m.file,url:URL.createObjectURL(m.file),clip:isClip(m.file),start:0,scene:m.scene}));items.sort((x,y)=>(x.scene??999)-(y.scene??999));
  list();renderScenes();
  const placed=items.filter(x=>x.scene!=null).length;
  say2((items.filter(x=>x.clip).length>12?'More than 12 video clips may fail on a phone. ':'')+placed+' of '+items.length+' pictures placed on scenes'+(named?' by the number in the file name':'')+'.'+(extra?' '+extra+' extra version(s) were skipped.':'')+(!named?' File names had no scene numbers, so they were placed in the order they were created. Check each scene.':'')+(n&&placed<n?' '+(n-placed)+' scene(s) are still empty.':''));
 }catch(e){say2(e.message||'Could not read this ZIP.')}};

// ---- visual type hint
const VTIPS={image:'',video:'Each scene is a video clip, so about 6 clips for a 45 second Short. Free Flow gives 50 credits a day and a clip costs 10 (check Flow for the current cost), so it can take a couple of days. Generate the script again after changing this.',mix:'Only the hook and the twist are videos, so it fits the free daily credits better. Generate the script again after changing this.'};
const paintVtip=()=>$('vtip').textContent=VTIPS[vtype()]||'';
$('vtype').addEventListener('change',paintVtip);paintVtip();
