import {api} from './app.js';
const cal=document.querySelector('#calendar'), label=document.querySelector('#month-label');
const dayEvents=document.querySelector('#day-events'),selectedLabel=document.querySelector('#selected-label');
const newButton=document.querySelector('#new-event'), dialog=document.querySelector('#event-dialog');
const warning=document.querySelector('#existing-warning'), form=document.querySelector('#event-form');
let month=new Date(),selected='',events=[];
month=new Date(month.getFullYear(),month.getMonth(),1);
const iso=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const onDay=(ev,day)=>ev.start_date<=day&&ev.end_date>=day;
async function renderMonth(){
  events=await api('GET','/api/events');label.textContent=month.toLocaleString(undefined,{month:'long',year:'numeric'});
  cal.replaceChildren();for(const name of ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']){const head=document.createElement('strong');head.textContent=name;cal.append(head)}
  const offset=(month.getDay()+6)%7;for(let i=0;i<offset;i++)cal.append(document.createElement('span'));
  const last=new Date(month.getFullYear(),month.getMonth()+1,0).getDate();let occupied=false;
  for(let n=1;n<=last;n++){const date=iso(new Date(month.getFullYear(),month.getMonth(),n));const has=events.some(ev=>onDay(ev,date));occupied||=has;
    const button=document.createElement('button');button.type='button';button.className='calendar-date';button.textContent=n;
    if(has){const dot=document.createElement('span');dot.className='event-dot';dot.setAttribute('aria-label','Event scheduled');button.append(dot)}
    if(date===selected)button.classList.add('selected');button.onclick=()=>selectDay(date);cal.append(button)}
  document.querySelector('#empty-month').hidden=occupied;
}
async function selectDay(date){selected=date;selectedLabel.textContent=new Date(date+'T12:00:00').toLocaleDateString(undefined,{dateStyle:'long'});
  const items=await api('GET','/api/events?date='+encodeURIComponent(date));dayEvents.replaceChildren();
  for(const ev of items){const card=document.createElement('article');card.className='event-list-card';const title=document.createElement('h3');title.textContent=ev.title;
    const details=document.createElement('p');details.textContent=`${ev.start_date} – ${ev.end_date} · ${ev.participant_count} participants · ${ev.certificate_count} certificates`;
    const open=document.createElement('a');open.href=`/events/${ev.id}`;open.textContent='Open';const brochure=document.createElement('a');brochure.href=`/brochure/${ev.id}`;brochure.textContent='Brochure';card.append(title,details,open,brochure);dayEvents.append(card)}
  newButton.hidden=false;await renderMonth();}
function showForm(){form.reset();form.elements.start_date.value=selected;form.elements.end_date.value=selected;dialog.showModal()}
newButton.onclick=()=>events.some(ev=>onDay(ev,selected))?warning.showModal():showForm();
document.querySelector('#view-existing').onclick=()=>{warning.close();dayEvents.querySelector('a')?.focus()};
document.querySelector('#schedule-anyway').onclick=()=>{warning.close();showForm()};
document.querySelector('#cancel-existing').onclick=()=>warning.close();
document.querySelector('#cancel-event').onclick=()=>dialog.close();
form.onsubmit=async e=>{e.preventDefault();try{const data=Object.fromEntries(new FormData(form));const result=await api('POST','/api/events',data);dialog.close();await selectDay(selected);window.location.href=`/brochure/${result.id}`}catch(error){document.querySelector('#event-error').textContent=Object.values(error.data?.errors||{}).join(' ')||error.message}};
document.querySelector('#previous').onclick=()=>{month=new Date(month.getFullYear(),month.getMonth()-1,1);renderMonth()};
document.querySelector('#next').onclick=()=>{month=new Date(month.getFullYear(),month.getMonth()+1,1);renderMonth()};
renderMonth();
