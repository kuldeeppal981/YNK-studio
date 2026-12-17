// Several projects: each one is a snapshot (settings, script, photos, clips, voice, music) kept on the phone.
(function(){
const LK='plist',CK='pcur';
const rd=k=>{try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}};
const put=(k,v)=>{try{v==null?localStorage.removeItem(k):localStorage.setItem(k,v)}catch(e){}};
let plist=rd(LK)||[],cur=localStorage.getItem(CK)||'';
if(!cur){cur='p'+Date.now();put(CK,cur)}
const store=()=>put(LK,JSON.stringify(plist));
const hasContent=()=>!!(sceneCount().d||items.length||$('script').value.trim()||$('atopic').value.trim()||$('topic').value.trim());
const nameNow=()=>{const {d}=sceneCount();return (d&&(d.title||d.yt_title))||$('atopic').value.trim()||$('topic').value.trim()||'Untitled project'};
async function thumb(){const f=items.find(x=>!x.clip);if(!f)return '';
 try{const im=await createImageBitmap(f.file),k=Math.min(1,96/Math.max(im.width,im.height)),o=document.createElement('canvas');o.width=Math.max(1,Math.round(im.width*k));o.height=Math.max(1,Math.round(im.height*k));o.getContext('2d').drawImage(im,0,0,o.width,o.height);return o.toDataURL('image/jpeg',.7)}catch(e){return ''}}
async function snap(){
 clearTimeout(later);try{await saving}catch(e){}
 await writeProject();
 const project=await idb('readonly',s=>s.get('project')),lenKey='len_'+$('fmt').value;
 const rec={ui:localStorage.getItem('ui'),script:localStorage.getItem('script'),fmt:localStorage.getItem('fmt'),lenKey,len:localStorage.getItem(lenKey),project};
 await idb('readwrite',s=>s.put(rec,'proj_'+cur));
 const {d,n,got}=sceneCount(),entry={id:cur,title:nameNow(),meta:(isLong()?'Long':'Short')+' · '+styleName()+(d?' · '+got+' of '+n+' scenes':items.length?' · '+items.length+' clips':''),thumb:await thumb(),at:Date.now()};
 plist=plist.filter(x=>x.id!==cur);plist.unshift(entry);store()}
window.snapKeys=async()=>{const out=[];for(const k of await idb('readonly',s=>s.getAllKeys()))if(String(k).startsWith('proj_')){const r=await idb('readonly',s=>s.get(k)),p=r&&r.project;
  if(p){for(const x of p.items||[])out.push(x.key);for(const x of [p.voice,p.music])if(x)out.push(x.key)}}return out};
async function openProject(id){if(busy)return;
 const rec=await idb('readonly',s=>s.get('proj_'+id));if(!rec){alert('This project could not be found.');return}
 if(hasContent())await snap();else plist=plist.filter(x=>x.id!==cur);
 put('ui',rec.ui);put('script',rec.script);put('fmt',rec.fmt);if(rec.lenKey)put(rec.lenKey,rec.len);
 await idb('readwrite',s=>rec.project?s.put(rec.project,'project'):s.delete('project'));
 plist=plist.filter(x=>x.id!==id);store();put(CK,id);location.reload()}
async function newProject(){if(busy)return;
 if(hasContent()){if(!confirm('Start a new project? The current one is saved in My projects.'))return;await snap()}
 const ui=rd('ui')||{};for(const k of ['atopic','topic','hook','tt'])if(k in ui)ui[k]='';put('ui',JSON.stringify(ui));put('script',null);
 await idb('readwrite',s=>s.delete('project'));put(CK,'p'+Date.now());location.reload()}
async function removeProject(id){if(!confirm('Delete this project? Its script, photos and clips will be removed from the app. Saved videos stay.'))return;
 await idb('readwrite',s=>s.delete('proj_'+id));plist=plist.filter(x=>x.id!==id);store();try{await writeProject()}catch(e){}paint()}
function paint(){const box=$('pjl');if(!box)return;box.textContent='';const rest=plist.filter(x=>x.id!==cur);
 $('pjm').textContent=rest.length?'Tap a project to open it. Your current work is saved first.':'No other projects yet. Tap New project on the home screen to start another one. The current one is kept here.';
 for(const p of rest){const row=document.createElement('div');row.className='pjrow';
  const b=document.createElement('button');b.type='button';b.className='proj';
  const im=document.createElement('img');im.className='pth';im.alt='';im.src=p.thumb||'demo/real.jpg';
  const tx=document.createElement('span');tx.className='tx';const t=document.createElement('b');t.textContent=p.title;const m=document.createElement('span');m.className='d';m.textContent=p.meta;tx.append(t,m);b.append(im,tx);b.onclick=()=>openProject(p.id);
  const x=document.createElement('button');x.type='button';x.className='pjx';x.textContent='✕';x.setAttribute('aria-label','Delete project');x.onclick=()=>removeProject(p.id);
  row.append(b,x);box.append(row)}}
window.paintProjects=()=>{paint();const n=plist.filter(x=>x.id!==cur).length;if($('pjcount'))$('pjcount').textContent=n?n+(n>1?' others':' other'):'None yet'};
$('newp').onclick=newProject;
window.projectsPage=()=>{paint()};
paintProjects();
})();
