import {api} from './app.js';
const wizard=document.querySelector('#wizard'),id=wizard.dataset.eventId,initial=JSON.parse(document.querySelector('#wizard-data').textContent);
let step=1,selectedTheme=initial.theme_id,days=initial.days,people=initial.people;
const error=document.querySelector('#wizard-error');
const field=(n,s=step)=>wizard.querySelector(`[data-step="${s}"] [name="${n}"]`);
const value=(n,s=step)=>field(n,s)?.value||'';
const input=(name,val='',type='text')=>{const el=document.createElement('input');el.name=name;el.type=type;el.value=val||'';return el};
const select=(name,options,val)=>{const el=document.createElement('select');el.name=name;for(const option of options){const item=document.createElement('option');item.value=option;item.textContent=option.replace('_',' ');item.selected=option===val;el.append(item)}return el};
function row(container,fields,index){const box=document.createElement('div');box.className='repeat-row';for(const [name,element] of fields){const label=document.createElement('label');label.textContent=name.replace('_',' ');label.append(element);box.append(label)}const up=document.createElement('button');up.type='button';up.textContent='↑';up.onclick=()=>{if(box.previousElementSibling)container.insertBefore(box,box.previousElementSibling)};
 const down=document.createElement('button');down.type='button';down.textContent='↓';down.onclick=()=>{if(box.nextElementSibling)container.insertBefore(box.nextElementSibling,box)};
 const remove=document.createElement('button');remove.type='button';remove.textContent='Delete';remove.onclick=()=>box.remove();box.append(up,down,remove);container.append(box);return box}
function addSession(data={}){const c=document.querySelector('#schedule-rows');row(c,[['day no',input('day_no',data.day_no||1,'number')],['date',input('date',data.date,'date')],['time range',input('time_range',data.time_range)],['title',input('title',data.title)]])}
function personCounts(){const roles=[...document.querySelectorAll('#people-rows [name="role"]')].map(el=>el.value);return {coordinators:roles.filter(role=>role==='coordinator').length,resources:roles.filter(role=>role!=='coordinator').length}}
function addPerson(data={}){const c=document.querySelector('#people-rows');const box=row(c,[['name',input('name',data.name)],['designation',input('designation',data.designation)],['organisation',input('organisation',data.organisation)],['role',select('role',['resource','chief_guest','guest','judge','speaker','coordinator'],data.role||'resource')],['photo',input('photo','','file')]]);box.dataset.id=data.id||'';box.querySelector('[name="photo"]').accept='.jpg,.png,image/jpeg,image/png';const role=box.querySelector('[name="role"]');let previous=role.value;role.onchange=()=>{const counts=personCounts();if(counts.resources>8||counts.coordinators>2){role.value=previous;error.textContent='Maximum 8 resource persons and 2 coordinators.'}else{previous=role.value;error.textContent=''}}}
days.forEach(addSession);people.forEach(addPerson);
document.querySelector('#add-session').onclick=()=>{if(document.querySelectorAll('#schedule-rows .repeat-row').length>=5){error.textContent='Maximum 5 schedule rows.';return}addSession()};
document.querySelector('#add-person').onclick=()=>{const counts=personCounts();if(counts.resources>=8&&counts.coordinators>=2){error.textContent='Maximum 8 resource persons and 2 coordinators.';return}addPerson({role:counts.resources>=8?'coordinator':'resource'})};
function readRows(selector,keys){return [...document.querySelectorAll(selector)].map(box=>Object.fromEntries(keys.map(k=>[k,box.querySelector(`[name="${k}"]`)?.value||''])))}
const description=document.querySelector('#description');description.oninput=()=>document.querySelector('#description-count').textContent=description.value.length;description.oninput();
function show(n){step=n;for(const section of document.querySelectorAll('.wizard-pages section[data-step]'))section.hidden=Number(section.dataset.step)!==n;document.querySelector('#back-step').hidden=n===1;document.querySelector('#next-step').hidden=n===6;error.textContent='';if(n===5)refresh()}
async function refresh(){document.querySelector('#brochure-preview').src=`/brochure/${id}/preview?version=${Date.now()}`}
document.querySelector('#refresh-preview').onclick=refresh;
document.querySelector('#change-theme').onclick=()=>document.querySelector('#theme-grid').hidden=false;
document.querySelectorAll('#theme-grid [data-theme]').forEach(button=>button.onclick=()=>{selectedTheme=button.dataset.theme;document.querySelector('#theme-grid').hidden=true;document.querySelector('#recommended-theme').textContent=`Selected theme: ${button.textContent} (overridden)`});
async function updateRecommendation(){const result=await api('POST','/api/theme/recommend',{title:value('title',1),event_type:value('event_type',1),description:value('description',2)});if(!selectedTheme||selectedTheme===initial.theme_id)selectedTheme=result.theme_id;
 document.querySelector('#recommended-theme').textContent=`Recommended: ${result.name} · Matched on: ${result.hits.join(', ')||'general event'} (score ${result.score})`}
updateRecommendation();
document.querySelector('#back-step').onclick=()=>show(Math.max(1,step-1));
document.querySelector('#next-step').onclick=async()=>{try{let body;
 if(step===1)body=Object.fromEntries(['title','event_type','department','venue','start_date','end_date'].map(k=>[k,value(k)]));
 if(step===2)body={description:value('description'),cert_outcome:value('cert_outcome'),sessions:readRows('#schedule-rows .repeat-row',['day_no','date','time_range','title'])};
 if(step===3){body=new FormData();body.append('payload',JSON.stringify({people:readRows('#people-rows .repeat-row',['name','designation','organisation','role']).map((p,i)=>({...p,id:document.querySelectorAll('#people-rows .repeat-row')[i].dataset.id}))}));document.querySelectorAll('#people-rows .repeat-row').forEach((box,i)=>{const file=box.querySelector('[name="photo"]').files[0];if(file)body.append(`photo_${i}`,file)})}
 if(step===4)body={theme_id:selectedTheme,reg_url:value('reg_url'),brochure_template:document.querySelector('[name="brochure_template"]:checked').value};
 if(step===5)body={};
 const result=await api('POST',`/brochure/${id}/step/${step}`,body);if(step===1||step===2)await updateRecommendation();show(result.next_step)}catch(e){error.textContent=Object.values(e.data?.errors||{}).join(' ')||e.message}};
document.querySelector('#generate-pdf').onclick=async()=>{try{const blob=await api('POST',`/brochure/${id}/step/6`,{});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`brochure_${id}.pdf`;link.click();setTimeout(()=>URL.revokeObjectURL(url),60000)}catch(e){error.textContent=e.message}};
show(1);
