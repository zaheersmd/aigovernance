const sso=document.documentElement.dataset.sso==='true'
const $=s=>document.querySelector(s), modal=$('dialog')
let token=sso?null:location.hash.slice(1)||sessionStorage.keyA||'', data, company=0,page='Overview',days=7,q='',filter='',timer
history.replaceState(null,'','/')
const paths={
Overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
Agents:'M5 6h14q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V8q0-2 2-2 M12 6V2 M8 11v2 M16 11v2 M9 16h6 M1 11v4 M23 11v4',
Companies:'M3 21V3h12v18 M15 9h6v12 M1 21h22 M7 7h1 M11 7h.5 M7 11h1 M11 11h.5 M7 15h1 M11 15h.5',
Policies:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6z M8 12l3 3 5-6',
Approvals:'M9 4H5v18h14V4h-4 M9 2h6v5H9z M8 14l3 3 5-6',
'Audit log':'M3 12a9 9 0 1 0 2-6L2 9 M2 4v5h5 M12 7v6l4 2',
Integration:'M8 3v5 M16 3v5 M5 8h14v3a7 7 0 0 1-14 0z M12 18v4',
plus:'M12 5v14 M5 12h14',arrow:'M4 12h16m-6-6 6 6-6 6',close:'M6 6l12 12M18 6 6 18',
refresh:'M21 10a9 9 0 1 0-2 8 M21 4v6h-6',menu:'M3 6h18M3 12h18M3 18h18',
Block:'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0 M6 6l12 12',activity:'M2 12h5l3-9 4 18 3-9h5',
play:'M6 4v16l13-8z',date:'M3 5h18v16H3zM3 10h18M8 3v4M16 3v4'}
const icon=k=>'<svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>'
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const colors=['#0aa58e','#efab35','#eb6571','#597be5','#8868dd']
const theme=i=>'style="--fg:'+['#00816e','#a96808','#c43e52','#4167cb','#7652c8'][i]+';--bg:'+colors[i]+'19"'
const pill=v=>'<span class="pill" '+theme(['Low','Allow','Active','Approved','Redeemed'].includes(v)?0:['Review','Pending','Medium'].includes(v)?1:['Block','Rejected','High','Paused'].includes(v)?2:3)+'><i class="dot"></i>'+esc(v)+'</span>'
function visible(go){
 if(!sso||!data)return true
 const cmd=go.split(':')[0]
 if(cmd=='admin')return false
 if(['review','Approved','Rejected'].includes(cmd))return data.role=='reviewer'
 if(['register','simulate','edit','agent','hold','rotate','pause','limits','revoke','company'].includes(cmd))return ['platform','operator'].includes(data.role)
 return true
}
const btn=(go,label,cls='')=>!visible(go)?'':'<button type="button" class="'+cls+'" data-go="'+esc(go)+'">'+label+'</button>'
const options=(values,selected)=>values.map(v=>{let [id,n]=Array.isArray(v)?v:[v,v];return '<option value="'+esc(id)+'" '+(id==selected?'selected':'')+'>'+esc(n)+'</option>'}).join('')
const title=(name,desc,buttons='')=>'<div class="head"><div><h1>'+name+'</h1><p>'+desc+'</p></div><div class="actions">'+buttons+'</div></div>'
const table=(headers,body,top='')=>'<div class="card">'+top+'<div class="scroll"><table><thead><tr>'+headers.split('|').map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+body.join('')+'</tbody></table></div>'+(!body.length?'<div class="empty">No matching records</div>':'')+'</div>'
const tr=(cells,go='')=>'<tr '+(go?'data-go="'+go+'"':'')+'>'+cells.map(v=>'<td>'+v+'</td>').join('')+'</tr>'
const scoped=arr=>arr.filter(v=>!company||v.c===company)
const org=id=>data.companies.find(o=>o.id==id),agent=id=>data.agents.find(a=>a.id==id)
const cname=id=>esc(org(id)?.name), paused=a=>a.paused||org(a.c).paused
const pending=()=>scoped(data.requests).filter(r=>r.status=='Pending')
const stamp=t=>new Date(t*1000).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
const label=a=>a?'<div class="flex"><span class="tile" '+theme((a.id+2)%5)+'>'+icon('Agents')+'</span><b>'+esc(a.name)+'</b></div>':'Company'
function toast(msg){clearTimeout(timer);$('#toast').textContent=msg;timer=setTimeout(()=>$('#toast').textContent='',3800)}
async function api(path,x={}){
 let r=await fetch('/'+path,{method:'POST',headers:{...(sso?{'X-Aegis':'console'}:{Authorization:'Bearer '+token}),'Content-Type':'application/json'},body:JSON.stringify(x)})
 let res=await r.json();if(!r.ok)throw Error(res.error);return res
}
async function load(){
 data=await api('state');if(!sso)sessionStorage.keyA=token
 if(!data.admin)company=data.companies[0].id
 render()
}
const register=()=>btn(data.companies.length?'register':'company',icon('plus')+(data.companies.length?'Register agent':'Add company'),'primary')
function render(){
 let nav=k=>btn(k,icon(k)+k+(k=='Approvals'&&pending().length?'<b>'+pending().length+'</b>':''),'nav '+(page==k?'active':''))
 $('aside').innerHTML='<div class="brand"><svg viewBox="0 0 36 40"><path fill="#41dec1" d="M18 1 35 7v11Q34 31 18 39 2 31 1 18V7z"/><path fill="#102238" d="M7 26 17 8h2l10 18-6-2-5-9-5 9z"/><path fill="#102238" d="m18 22 4 6-4 3-4-3z"/></svg><div>Aegis<small>AI Governance</small></div></div><div class="label">WORKSPACE</div>'+['Overview','Agents','Companies'].map(nav).join('')+'<div class="label">GOVERNANCE</div>'+['Policies','Approvals','Audit log'].map(nav).join('')+'<div class="label">DEVELOPERS</div>'+nav('Integration')+'<div class="profile"><span class="avatar">'+(data.admin?'GA':'CA')+'</span><div>'+(sso?esc(data.role):((data.admin?'Group':'Company')+' admin'))+'<small>'+btn('logout','Sign out','bare')+'</small></div></div>'
 $('main').innerHTML='<header><div class="flex">'+btn('menu',icon('menu'),'icon mobile')+icon('Companies')+'<select aria-label="Company" id="scope">'+options([...(data.admin?[[0,'All companies']]:[]),...data.companies.map(o=>[o.id,o.name])],company)+'</select></div><div class="flex"><span class="live">Updated '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})+'</span>'+btn('refresh',icon('refresh')+' Refresh','mini')+'</div></header><section></section>'
 $('#scope').onchange=e=>{company=+e.target.value;goto(page)}
 $('section').innerHTML=({Overview:overview,Agents:agents,Companies:companies,Policies:policies,Approvals:approvals,'Audit log':audit,Integration:integration})[page]()
 if($('#days'))$('#days').onchange=e=>{days=+e.target.value;render()}
 if($('#query'))$('#query').oninput=e=>{q=e.target.value;$('#results').innerHTML=results()}
 if($('#filter'))$('#filter').onchange=e=>{filter=e.target.value;render()}
}
function line(values,w,h,max,idx,fill=true){
 let pts=values.map((v,i)=>[i*w/(values.length-1),h-v*h/max])
 let path='M'+pts[0]+pts.slice(1).map(([x,y],i)=>{let [a,b]=pts[i],m=(a+x)/2;return ' C'+m+' '+b+' '+m+' '+y+' '+x+' '+y}).join('')
 let color=colors[idx],id='grad'+idx+'x'+w
 return (fill?'<defs><linearGradient id="'+id+'" x2="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".21"/><stop offset="1" stop-color="'+color+'" stop-opacity=".01"/></linearGradient></defs><path d="'+path+' L'+w+' '+h+' H0Z" fill="url(#'+id+')"/>':'')+'<path d="'+path+'" stroke="'+color+'" fill="none" stroke-width="2.3" vector-effect="non-scaling-stroke"/>'
}
function overview(){
 let aa=scoped(data.agents),cc=data.companies.filter(o=>!company||company==o.id),pp=pending(),now=Date.now(),date=i=>new Date(now-(days-1-i)*86400000).toLocaleDateString('en-GB',{month:'short',day:'numeric'})
 let buckets=Array.from({length:days},()=>[0,0,0])
 for(let e of scoped(data.events)){let i=days-1-Math.floor((now-e.ts*1000)/86400000),j=['Allow','Review','Block'].indexOf(e.result);if(buckets[i]&&j>=0)buckets[i][j]++}
 let series=[0,1,2].map(j=>buckets.map(b=>b[j])),total=buckets.map(b=>b.reduce((a,b)=>a+b)),sum=a=>a.reduce((v,w)=>v+w,0),max=Math.ceil(Math.max(...total,1)/40)*40
 let metric=(go,k,name,v,detail,i,s)=>'<div class="card" data-go="'+go+'"><div class="flex"><span class="tile" '+theme(i)+'>'+icon(k)+'</span>'+name+'</div><div class="number">'+v.toLocaleString()+'</div><small>'+detail+'</small>'+(s?'<svg class="spark" viewBox="-1 -2 104 36" preserveAspectRatio="none">'+line(s,100,32,Math.max(1,...s),i)+'</svg>':'')+'</div>'
 let graph='<svg class="graph" viewBox="0 0 550 206" preserveAspectRatio="none" font-size="11" fill="#788699">'+[0,1,2,3,4].map(i=>'<text x="28" text-anchor="end" y="'+(14+i*42)+'">'+max*(4-i)/4+'</text><path d="M38 '+(10+i*42)+'h500" stroke="#e7ecf0" stroke-dasharray="4 3"/>').join('')+'<g transform="translate(38 10)">'+series.map((s,i)=>line(s,500,168,max,i,!i)).join('')+buckets.map((b,i)=>'<rect x="'+(i*500/(days-1)-250/(days-1))+'" width="'+500/(days-1)+'" height="168" fill="transparent"><title>'+date(i)+' · '+b[0]+' allowed, '+b[1]+' review, '+b[2]+' blocked</title></rect>').join('')+'</g>'+buckets.map((b,i)=>days==7||i%5==0||i==29?'<text x="'+(38+490*i/(days-1))+'" y="201" text-anchor="middle">'+date(i)+'</text>':'').join('')+'</svg>'
 let risk=['Low','Medium','High'],counts=risk.map(r=>aa.filter(a=>a.risk==r).length),low=100*counts[0]/(aa.length||1),med=100*counts[1]/(aa.length||1)+low
 return (sso?'<div class="identity">Signed in as '+esc(data.subject)+' · '+esc(data.role)+' · Company IDs are listed under Companies</div>':'')+title('Governance overview',company?cname(company)+' · Agent activity and policy enforcement':'Monitor AI agents and policy decisions across your companies.', '<select id="days" aria-label="Activity period">'+options([[7,'Last 7 days'],[30,'Last 30 days']],days)+'</select>'+register())+
 '<div class="metrics">'+metric('Agents','Agents','Total agents',aa.length,aa.filter(a=>!paused(a)).length+' active · '+cc.length+(cc.length==1?' company':' companies'),3)+metric('Audit log','activity','Policy checks',sum(total),'Last '+days+' days',0,total)+metric('blocked','Block','Blocked actions',sum(series[2]),'Last '+days+' days',2,series[2])+metric('Approvals','Approvals','Pending approvals',pp.length,'Awaiting review',1)+'</div>'+
 '<div class="charts"><div class="card pad"><div class="row"><h2>Agent activity</h2><small>Policy checks</small></div><div class="legend">'+['Allowed','Review required','Blocked'].map((n,i)=>'<span><i class="dot" style="--fg:'+colors[i]+'"></i>'+n+'</span>').join('')+'</div>'+graph+'</div><div class="card pad"><h2>Agent risk distribution</h2><div class="donut" style="background:'+(aa.length?'conic-gradient(#0aa58e '+low+'%,#efad3f 0 '+med+'%,#eb6571 0)':'#eee')+'"><div class="hole"><b>'+aa.length+'</b><small>Total agents</small></div></div>'+risk.map((r,i)=>'<div class="row risk"><span><i class="dot" style="--fg:'+colors[i]+'"></i>'+r+' risk</span><div class="flex"><span class="muted">'+Math.round(100*counts[i]/(aa.length||1))+'%</span><b>'+counts[i]+'</b></div></div>').join('')+'</div></div>'+
 table('Agent|Company|Requested action|Submitted|Status|',pp.slice(0,5).map(r=>tr([label(agent(r.a)),cname(r.c),esc(r.action),stamp(r.ts),pill(r.status),btn('review:'+r.id,'Review '+icon('arrow'),'bare')])), '<div class="bar"><h2>Pending approvals</h2>'+btn('Approvals','View all '+icon('arrow'),'bare')+'</div>')
}
function goto(p){q=filter='';page=p;render();window.scrollTo(0,0)}
function toolsList(opts){return '<div class="tools"><input id="query" aria-label="Search" placeholder="Search records…" value="'+esc(q)+'"><select id="filter" aria-label="Filter">'+options([['','All statuses'],...opts],filter)+'</select></div><div id="results">'+results()+'</div>'}
function agents(){return title('Agent registry','Select an agent to manage access or rotate its gateway key.',btn('simulate',icon('play')+' Test action')+register())+toolsList(['Active','Paused'])}
function audit(){return title('Audit log','Latest 50,000 available events · Displaying up to 500 matches.',btn('export',sso?'Export full history':'Export JSON'))+toolsList(['Allow','Block','Review','Approved','Rejected','Redeemed','Change'])}
function matching(){return scoped(page=='Agents'?data.agents:data.events).filter(v=>(!filter||filter==(page=='Agents'?(paused(v)?'Paused':'Active'):v.result))&&[org(v.c).name,agent(v.a)?.name,v.owner,v.name,v.risk,v.action,v.actor,v.detail].join(' ').toLowerCase().includes(q.toLowerCase()))}
function results(){let list=matching()
 return page=='Agents'?table('Agent|Company|Owner|Risk|Status|',list.map(a=>tr([label(a),cname(a.c),esc(a.owner),pill(a.risk),pill(paused(a)?'Paused':'Active'),btn('agent:'+a.id,'Manage','mini')],'agent:'+a.id))):
 table('Time|Company / Agent|Action|Result|Source|Details',list.slice(0,500).map(e=>tr([stamp(e.ts),cname(e.c)+'<small>'+esc(agent(e.a)?.name)+'</small>',esc(e.action),pill(e.result),esc(e.actor),'<div class="wrap">'+esc(e.detail)+'</div>'])))}
function companies(){return title('Companies','Manage each company’s agents and administrative access.',data.admin?btn('company',icon('plus')+' Add company','primary'):'')+'<div class="grid">'+data.companies.filter(o=>!company||company==o.id).map(o=>'<div class="card"><div class="row"><h2>'+esc(o.name)+(sso?' #'+o.id:'')+'</h2>'+pill(o.paused?'Paused':'Active')+'</div><p>'+data.agents.filter(a=>a.c==o.id).length+' agents · '+pending().filter(r=>r.c==o.id).length+' pending approvals</p><div class="actions">'+btn('open:'+o.id,'View agents')+btn('hold:'+o.id,o.paused?'Resume':'Pause all','danger')+(data.admin?btn('admin:'+o.id,'Admin key','bare'):'')+'</div></div>').join('')+'</div>'}
function policies(){return title('Policies','Each company sets its own action rules. Unknown actions are blocked.',btn('simulate',icon('play')+' Test action','primary'))+table('Company|Action|Decision|',scoped(data.rules).map(r=>tr([cname(r.c),esc(r.action),pill(r.mode),btn('edit:'+data.rules.indexOf(r),'Edit rule','mini')])))}
function approvals(){return title('Approvals','Requests expire 24 hours after submission. Test requests cannot authorize real actions.')+table('Agent|Company|Action|Details|Submitted|',pending().map(r=>tr([label(agent(r.a)),cname(r.c),esc(r.action)+'<small>'+source(r)+'</small>','<div class="wrap">'+esc(r.detail)+'</div>',stamp(r.ts),btn('review:'+r.id,'Review','primary')])))}
function source(r){return r.id.startsWith('test_')?'Test request':'Gateway'}
function integration(){if(sso)return productionGuide();return title('Gateway integration','Use the gateway key from an agent’s Manage menu.',btn('Agents','Manage agents','primary'))+'<div class="card pad"><h2>1. Check before each tool call</h2><p>Keep the key in your trusted gateway. Use a canonical description with the target and a digest of the exact operation. Omit secrets and personal data.</p><div class="note"><code>POST /evaluate<br>Authorization: Bearer &lt;gateway key&gt;<br>Content-Type: application/json<br><br>{"action":"Send email","detail":"Template 8 to account 253 · digest …"}</code></div><br><h2>2. Enforce the decision</h2><p>Execute once on Allow. Stop on Block or any error. On Review, store the immutable operation with the returned request ID. Never allow an agent to choose its own action label or approval ID.</p><div class="note"><code>POST /redeem<br>Authorization: Bearer &lt;gateway key&gt;<br><br>{"request":"&lt;request ID&gt;"}</code></div><br><h2>3. Validate the approval</h2><p>Review means still pending. Only execute an Allow response matching the original action and detail. A successful redemption consumes the approval. A pause or policy edit invalidates outstanding requests across that company.</p></div>'}
const input=(name,title,values,sel)=>'<label>'+title+(values?'<select required name="'+name+'">'+options(values,sel)+'</select>':'<input name="'+name+'" required maxlength="'+(name=='detail'?240:80)+'" autocomplete="off">')+'</label>'
function show(name,body,submit,callback){
 modal.innerHTML='<form><div class="row"><h2>'+esc(name)+'</h2>'+btn('close',icon('close'),'bare')+'</div>'+body+'<p role="alert" style="color:#b32a43"></p>'+(submit?'<div class="actions">'+btn('close','Cancel')+'<button class="primary">'+submit+'</button></div>':'')+'</form>'
 modal.showModal()
 $('form').onsubmit=async e=>{e.preventDefault();let f=e.target,b=f.querySelector('.primary');b.disabled=true
 try{let x=Object.fromEntries(new FormData(f));if(x.c)x.c=+x.c;if(x.a)x.a=+x.a;await callback(x)}catch(err){f.querySelector('[role=alert]').textContent=err.message}finally{b.disabled=false}}
}
function form(name,body,submit,path,base={}){
 show(name,body,submit,async x=>{
 let r=await api(path,{...base,...x});modal.close();if(path=='company')company=r.id
 await load()
 if(r.token)show('New access key','<p>Copy this secret now. The previous key is no longer valid.</p><label>Private key<input readonly value="'+esc(r.token)+'"></label>'+btn('copy','Copy key','primary'))
 else if(r.decision)show('Decision · '+r.decision,'<p>'+esc(r.reason)+(r.request?' · Added to the approval queue.':'')+'</p>')
 else toast('Changes saved')
 })
}
const warning='<p>This invalidates all pending and unused approvals for this company.</p>'
async function action(go){
 let [k,id]=go.split(':'),a=agent(id),o=org(id)
 if(!visible(go))return; if(k=='menu')return $('aside').classList.toggle('open')
 $('aside').classList.remove('open')
 if(k=='close')return modal.close()
 if(k=='copy'){await navigator.clipboard.writeText($('dialog input').value);$('dialog [data-go=copy]').textContent='Copied';return}
 if(k=='logout'){if(sso)return location.assign('/oauth2/sign_out');sessionStorage.clear();return location.reload()}
 if(k=='refresh'){await load();return toast('Overview updated')}
 if(k=='blocked'){filter='Block';page='Audit log';return render()}
 if(k=='open'){company=+id;return goto('Agents')}
 if(k=='company')return form('Add company',input('name','Company name')+'<p>Six company rules will be created. Check Policies before granting access.</p>','Create company','company')
 if(k=='register')return form('Register agent',input('c','Company',data.companies.map(o=>[o.id,o.name]),company)+input('name','Agent name')+input('owner','Accountable team or owner')+input('risk','Risk classification',['Low','Medium','High'],'Medium')+'<p>Risk is a reporting label. Company policies determine access.</p>','Register agent','register')
 if(k=='limits')return grants(a)
 if(k=='revoke')return form('Revoke gateway access?', '<p>This disables the key and invalidates outstanding approvals for this agent.</p>','Revoke','revoke',{c:a.c,a:a.id})
 if(k=='agent')return show(a.name,'<p>'+cname(a.c)+' · '+esc(a.owner)+'</p><div class="actions">'+pill(a.risk)+pill(paused(a)?'Paused':'Active')+'</div>'+(org(a.c).paused?'<p>This company is paused.</p>':'')+'<div class="actions">'+(sso?btn('limits:'+id,'Permissions','primary')+btn('revoke:'+id,'Revoke key','danger'):'')+btn('rotate:'+id,'Rotate gateway key')+btn('pause:'+id,a.paused?'Resume agent':'Pause agent','danger')+'</div>')
 if(k=='rotate'||k=='admin')return form('Rotate '+(a&&k=='rotate'?'gateway':'company admin')+' key?','<p>This replaces the existing key for '+esc(k=='admin'?o.name:a.name)+'. Keep the new key private.</p>','Rotate key','rotate',k=='admin'?{c:o.id}:{c:a.c,a:a.id})
 if(k=='pause'||k=='hold'){let obj=k=='pause'?a:o;return form((obj.paused?'Resume ':'Pause ')+obj.name+'?',warning,'Confirm','pause',{c:k=='pause'?a.c:o.id,a:k=='pause'?a.id:null,paused:!obj.paused})}
 if(k=='edit'){let r=data.rules[id];return form(r.action,'<p>'+cname(r.c)+'</p>'+input('mode','Policy decision',['Allow','Review','Block'],r.mode)+warning,'Save rule','rule',{c:r.c,action:r.action})}
 if(k=='review'){let r=data.requests.find(r=>r.id==id);return show('Review request','<p>'+cname(r.c)+' · '+esc(agent(r.a).name)+'</p><div class="note"><b>'+esc(r.action)+'</b><br>'+esc(r.detail)+'</div><p>'+source(r)+' · Expires '+stamp(r.ts+86400)+'</p><div class="actions">'+btn('Rejected:'+id,'Reject','danger')+btn('Approved:'+id,'Approve once','primary')+'</div>')}
 if(['Rejected','Approved'].includes(k)){let r=data.requests.find(r=>r.id==id);await api('review',{c:r.c,request:id,status:k});modal.close();await load();return toast('Request '+k.toLowerCase())}
 if(k=='simulate'){
 let list=scoped(data.agents);if(!list.length)return toast('Register an agent first')
 return show('Test an action',input('a','Agent',list.map(a=>[a.id,org(a.c).name+' / '+a.name]))+input('action','Action',[...new Set(data.rules.map(r=>r.action))])+input('detail','Request details')+'<p>Company policy test only. Gateway grants, data classification and daily quota are checked on live calls.</p>','Run check',async x=>{let r=await api('simulate',{...x,c:agent(x.a).c});modal.close();await load();show('Decision · '+r.decision,'<p>'+r.reason+(r.request?' · Added to approvals.':'')+'</p>')})
 }
 if(k=='export'&&sso){return historyExport()}
 if(k=='export'){let link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(matching(),null,2)],{type:'application/json'}));link.download='audit.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);return}
 goto(k)
}
document.onclick=e=>{let b=e.target.closest('[data-go]');if(b)action(b.dataset.go).catch(err=>{modal.close();toast(err.message)});else if(e.target.closest('main'))$('aside').classList.remove('open')}
function login(){
 show('Aegis · AI Governance','<label>Administrator key<input required name="token" type="password"></label><p>Use the group key printed at startup or a company key issued by your administrator.</p>','Sign in',async x=>{token=x.token.trim();await load();modal.close()})
 modal.oncancel=e=>{if(!data)e.preventDefault()}
}
if(sso)load().catch(err=>{show('Access unavailable','<p>'+esc(err.message)+'</p><a href="/oauth2/sign_out">Sign out</a>')})
else if(token)load().catch(login);else login()


function grants(a){
 const cfg=a.limits
 const values=data.rules.filter(r=>r.c===a.c).map(r=>r.action)
 const boxes=values.map((v,i)=>'<label class="permission"><input name="g'+i+'" type="checkbox" '+(cfg.actions.includes(v)?'checked':'')+'>'+esc(v)+'</label>').join('')
 show('Agent permissions','<p>'+esc(a.name)+' · '+cname(a.c)+'</p><p>'+(!cfg.expires?'No active key':'Key expiry '+stamp(cfg.expires))+'</p><label>Approved model ID<input required name="model" maxlength="80" value="'+esc(cfg.model)+'" placeholder="team/model-v1"></label><label>Daily policy checks (UTC)<input type="number" min="1" max="100000" required name="quota" value="'+cfg.quota+'"></label>'+boxes+'<p>Only selected actions can reach company policy. Saving invalidates this agent’s approvals.</p>','Save permissions',async x=>{
 await api('limits',{c:a.c,a:a.id,actions:values.filter((v,i)=>x['g'+i]),model:x.model,quota:+x.quota})
 modal.close();await load();toast('Agent permissions saved')
 })
}
function productionGuide(){
 return title('Gateway integration','Use a separate trusted gateway for each agent.',btn('Agents','Manage agents','primary'))+
 '<div class="grid"><article class="card"><h2>1. Grant access</h2><p>Open Agents → Manage → Permissions. Set one model ID, daily quota and allowed actions. Configure Policies for the company. All rules start blocked.</p><h2>2. Issue a key</h2><p>Rotate the gateway key and store it in your secrets manager. Keys expire in 30 days. Never give a key to a model or an end user.</p></article><article class="card"><h2>3. Authorize the operation</h2><p>Run the supplied guarded_client.py integration. The gateway must derive its own trusted model and classification, generate a unique operation ID, and bind it to the exact tool arguments.</p><h2>4. Enforce the response</h2><p>Block on errors. A Review decision requires a reviewer in the same company and single-use redemption. The console test only evaluates company rules.</p></article></div>'
}
async function historyExport(){
 const parts=[];let after=0
 for(;;){
  const {events}=await api('history',{after})
  if(!events.length)break
  parts.push(events.filter(e=>!company||e.c===company).map(e=>JSON.stringify(e)+'\n').join(''))
  after=events.at(-1).id
  if(events.length<500)break
 }
 let link=document.createElement('a');link.href=URL.createObjectURL(new Blob(parts,{type:'application/x-ndjson'}))
 link.download='aegis-history.ndjson';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000)
}
