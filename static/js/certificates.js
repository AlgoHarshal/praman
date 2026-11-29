import {api} from './app.js';
const $ = id => document.getElementById(id);
const eventSelect = $('event-select');
const workspace = $('certificate-workspace');
const error = $('certificate-error');
let eventId = Number(workspace.dataset.event || 0);
let overview = null;
let importData = null;
const kinds = ['participation','winner','runner_up','third','resource','judge','organizer','custom'];
function fail(e){error.textContent = e.data?.errors ? Object.values(e.data.errors).join(' ') : e.message;}
function element(tag, text, className){const node=document.createElement(tag);node.textContent=text ?? '';if(className)node.className=className;return node;}
function button(label, handler, disabled=false){const node=element('button',label);node.type='button';node.disabled=disabled;node.addEventListener('click',handler);return node;}
async function load(){if(!eventId)return;error.textContent='';overview=await api('GET',`/api/certificates/${eventId}/overview`);const {event,participants,issued,locked}=overview;
 $('cert-theme').value=event.cert_theme_id||event.theme_id||'academic';document.querySelector(`[name="cert-template"][value="${event.cert_template||'01'}"]`).checked=true;document.querySelectorAll('[name="cert-template"]').forEach(input=>input.disabled=locked);$('cert-outcome').value=event.cert_outcome||'';countOutcome();$('cert-theme').disabled=locked;$('cert-outcome').disabled=locked;$('lock-note').hidden=!locked;
 const body=$('participant-rows');body.replaceChildren();for(const p of participants){const tr=document.createElement('tr');const cb=document.createElement('input');cb.type='checkbox';cb.className='participant-check';cb.value=p.id;const check=document.createElement('td');check.append(cb);tr.append(check,element('td',p.name),element('td',p.usn),element('td',p.email));const typeCell=document.createElement('td');const select=document.createElement('select');for(const kind of kinds){const option=new Option(kind.replaceAll('_',' '),kind);select.add(option);}select.value=p.category||'participation';select.addEventListener('change',()=>api('PATCH',`/api/participants/${p.id}`,{category:select.value}).catch(fail));typeCell.append(select);tr.append(typeCell);const actions=document.createElement('td');actions.className='cert-no-column';actions.append(button('Preview',()=>window.open(`/certificates/${eventId}/preview?participant_id=${p.id}&type=${encodeURIComponent(select.value)}`,'_blank')));actions.append(button('Remove',async()=>{try{await api('DELETE',`/api/participants/${p.id}`);await load();}catch(e){fail(e);}},!!p.certificate_id));if(p.cert_no)actions.append(element('span',p.cert_no,'cert-no-chip'));tr.append(actions);body.append(tr);}
 const activeIssued=issued.filter(c=>!c.revoked).length;const allDownload=$('all-issued-download');allDownload.textContent=`Download all issued (${activeIssued})`;allDownload.href=`/certificates/${eventId}/download?all=1`;allDownload.hidden=activeIssued===0;
 const issuedBody=$('issued-rows');issuedBody.replaceChildren();for(const c of issued){const tr=document.createElement('tr');tr.append(element('td',c.cert_no,'cert-no-column'),element('td',c.participant_name),element('td',c.cert_type),element('td',c.issued_on_display),element('td',c.revoked?'Revoked':'Issued'));const actions=document.createElement('td');const link=element('a','Re-download');link.href=`/certificates/${c.id}/pdf`;link.target='_blank';actions.append(link,button('Revoke',async()=>{if(!confirm(`Revoke ${c.cert_no}?`))return;try{await api('POST',`/api/certificates/${c.id}/revoke`,{});await load();}catch(e){fail(e);}},!!c.revoked));tr.append(actions);issuedBody.append(tr);}
}
function countOutcome(){$('outcome-count').textContent=`${$('cert-outcome').value.length} / 280`;}
eventSelect.addEventListener('change',()=>{const id=eventSelect.value;location.href=id?`/certificates?event=${id}`:'/certificates';});
async function saveDesign(){try{await api('POST',`/api/certificates/${eventId}/design`,{theme_id:$('cert-theme').value,template:document.querySelector('[name="cert-template"]:checked').value});}catch(e){fail(e);await load();}}
$('cert-theme').addEventListener('change',saveDesign);document.querySelectorAll('[name="cert-template"]').forEach(input=>input.addEventListener('change',saveDesign));
$('cert-outcome').addEventListener('input',countOutcome);
$('cert-outcome').addEventListener('blur',async()=>{if(!overview||overview.locked||$('cert-outcome').value===overview.event.cert_outcome)return;try{await api('POST',`/api/certificates/${eventId}/outcome`,{text:$('cert-outcome').value});overview.event.cert_outcome=$('cert-outcome').value;}catch(e){fail(e);await load();}});
$('select-all').addEventListener('change',e=>document.querySelectorAll('.participant-check').forEach(cb=>cb.checked=e.target.checked));
$('add-open').addEventListener('click',()=>$('add-dialog').showModal());$('import-open').addEventListener('click',()=>$('import-dialog').showModal());document.querySelectorAll('.close-dialog').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));
$('add-form').addEventListener('submit',async e=>{e.preventDefault();try{await api('POST',`/api/certificates/${eventId}/participants`,Object.fromEntries(new FormData(e.target)));e.target.reset();$('add-dialog').close();await load();}catch(err){fail(err);}});
$('import-people').addEventListener('click',async()=>{try{const result=await api('POST',`/api/certificates/${eventId}/import-people`,{});error.textContent=`Added ${result.imported} people.`;await load();}catch(e){fail(e);}});
$('import-form').addEventListener('submit',async e=>{e.preventDefault();try{importData=await api('POST',`/api/certificates/${eventId}/import`,new FormData(e.target));showImport();}catch(err){fail(err);}});
function showImport(){const map=$('import-mapping');map.replaceChildren();for(const field of ['name','usn','email','department']){const label=element('label',field);const select=document.createElement('select');select.dataset.field=field;select.add(new Option('—',''));for(const col of importData.columns)select.add(new Option(col,col));select.value=importData.suggested_mapping[field]||'';select.addEventListener('change',previewMapping);label.append(select);map.append(label);}previewMapping();$('import-preview').hidden=false;}
function previewMapping(){const mapping=Object.fromEntries([...$('import-mapping').querySelectorAll('select')].map(s=>[s.dataset.field,s.value]));const existing=new Set((overview?.participants||[]).map(p=>p.name.trim().replace(/\s+/g,' ').toLocaleLowerCase()));const seen=new Set();const counts={total:importData.rows.length,will_import:0,blank_name:0,duplicate_existing:0,duplicate_in_file:0};const body=$('import-rows');body.replaceChildren();for(const item of importData.rows){const raw=item.raw;const name=String(raw[mapping.name]??'').trim().replace(/\s+/g,' ');const identity=name.toLocaleLowerCase();let status;if(!identity){status='skip: blank name';counts.blank_name++;}else if(existing.has(identity)){status='skip: duplicate of existing participant';counts.duplicate_existing++;}else if(seen.has(identity)){status='skip: duplicate inside the file';counts.duplicate_in_file++;}else{status='will import';counts.will_import++;}if(identity)seen.add(identity);const email=String(raw[mapping.email]??'').trim();const warning=email&&!/^[^@\s]+@[^@\s]+\.[^@.\s]+$/.test(email)?' · invalid email':'';const tr=document.createElement('tr');if(status!=='will import')tr.className='skipped';tr.append(element('td',item.row_number),element('td',raw[mapping.name]??''),element('td',String(raw[mapping.usn]??'').trim().toUpperCase()),element('td',status+warning));body.append(tr);} $('import-summary').textContent=`${counts.total} rows · ${counts.will_import} will import · ${counts.blank_name} blank · ${counts.duplicate_existing} existing · ${counts.duplicate_in_file} duplicate in file`;}
$('import-confirm').addEventListener('click',async()=>{const mapping=Object.fromEntries([...$('import-mapping').querySelectorAll('select')].map(s=>[s.dataset.field,s.value]));try{const result=await api('POST',`/api/certificates/${eventId}/import/commit`,{mapping,rows:importData.rows,kind:importData.kind});$('import-dialog').close();error.textContent=`Imported ${result.imported}; skipped ${result.skipped}.`;await load();}catch(e){fail(e);}});
async function generate(mode){const ids=[...document.querySelectorAll('.participant-check:checked')].map(cb=>Number(cb.value));try{const result=await api('POST',`/api/certificates/${eventId}/generate`,{mode,participant_ids:ids,types:{},custom:{label:$('custom-label').value,body:$('custom-body').value}});$('job-panel').hidden=false;$('batch-download').hidden=true;poll(result.job_id);}catch(e){fail(e);}}
$('generate-selected').addEventListener('click',()=>generate('selected'));$('generate-all').addEventListener('click',()=>generate('all'));
function groupedResults(items, reasonField, label){
 if(!items.length)return `0 ${label}`;
 const groups=new Map();
 for(const item of items){const reason=item[reasonField]||'Unknown reason';if(!groups.has(reason))groups.set(reason,[]);groups.get(reason).push(item.name||'(removed)');}
 return `${items.length} ${label}: `+[...groups].map(([reason,names])=>`${reason} (${names.join(', ')})`).join('; ');
}
async function poll(jobId){
 try{
  const job=await api('GET',`/jobs/${jobId}`);
  $('job-progress').max=Math.max(job.total,1);$('job-progress').value=job.done;
  $('job-result').textContent=`${job.done}/${job.total} processed · ${job.issued} issued · ${groupedResults(job.skipped,'reason','skipped')} · ${groupedResults(job.failures,'error','failed')}${job.error?` · ${job.error}`:''}`;
  if(job.state==='running')setTimeout(()=>poll(jobId),1000);
  else{if(job.issued){$('batch-download').href=`/certificates/${eventId}/download`;$('batch-download').hidden=false;}await load();}
 }catch(e){fail(e);}
}
if(eventId)load().catch(fail);
