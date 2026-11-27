/* SPDX-License-Identifier: Apache-2.0 | Copyright 2026 Alessandro Pistella */
(function(){
'use strict';
const script=document.currentScript,base=new URL('bench/',script.src),model=window.BlackjackBench;
const dataPromise=fetch(new URL('bench-data-v1.json',base)).then(r=>{if(!r.ok)throw Error('Evidence could not be loaded');return r.json()});
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const fmt=(v,n=2)=>Number.isFinite(v)?v.toFixed(n):'-';
const get=(el,s)=>el.querySelector(s),all=(el,s)=>[...el.querySelectorAll(s)];
const val=(el,name)=>Number(get(el,`[name="${name}"]`).value);
const write=(el,key,value)=>{all(el,`[data-out="${key}"]`).forEach(x=>x.textContent=value)};
function palette(){const s=getComputedStyle(document.documentElement);return Object.fromEntries(['text','muted','line','signal','accent','link','surface'].map(k=>[k,s.getPropertyValue('--'+k).trim()]))}
function plot(canvas,lines,{xmin=0,xmax=1,ymin=0,ymax=1,xlabel='',ylabel='',cursor=null,bands=[],events=[],xformat=null,cursorSampling='nearest'}={}){
 const box=canvas.getBoundingClientRect(),width=Math.max(250,box.width),height=box.height||300,dpr=Math.min(devicePixelRatio||1,2);
 canvas.width=width*dpr;canvas.height=height*dpr;const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);const c=palette(),m={l:47,r:16,t:27,b:44},w=width-m.l-m.r,h=height-m.t-m.b;
 const x=t=>m.l+(t-xmin)/(xmax-xmin)*w,y=t=>m.t+h-(t-ymin)/(ymax-ymin)*h;
 ctx.clearRect(0,0,width,height);ctx.font='11px ui-monospace, monospace';ctx.lineWidth=1;
 bands.forEach(b=>{const a=Math.max(xmin,b.start),z=Math.min(xmax,b.end);if(z<=a)return;ctx.fillStyle=b.color||c.line;ctx.globalAlpha=.22;ctx.fillRect(x(a),m.t,x(z)-x(a),h);ctx.globalAlpha=1});
 for(let i=0;i<=4;i++){const n=ymin+(ymax-ymin)*i/4;ctx.strokeStyle=c.line;ctx.beginPath();ctx.moveTo(m.l,y(n));ctx.lineTo(width-m.r,y(n));ctx.stroke();ctx.fillStyle=c.muted;ctx.textAlign='right';ctx.fillText(fmt(n,Math.abs(n-Math.round(n))<1e-8?0:Math.abs(n*10-Math.round(n*10))<1e-8?1:2),m.l-7,y(n)+4)}
 for(let i=0;i<=4;i++){const n=xmin+(xmax-xmin)*i/4;ctx.fillStyle=c.muted;ctx.textAlign=i===0?'left':i===4?'right':'center';ctx.fillText(xformat?xformat(n):fmt(n,0),x(n),height-24)}
 ctx.fillStyle=c.muted;ctx.textAlign='left';ctx.fillText(ylabel,m.l,14);ctx.textAlign='right';ctx.fillText(xlabel,width-m.r,height-5);
 ctx.save();ctx.beginPath();ctx.rect(m.l,m.t,w,h);ctx.clip();
 lines.forEach(line=>{ctx.strokeStyle=line.color||c.signal;ctx.lineWidth=line.width||1.6;ctx.setLineDash(line.dash||[]);ctx.beginPath();let begun=false,prior=null;line.points.forEach(p=>{if(p[0]<xmin||p[0]>xmax||p[1]===null||!Number.isFinite(p[1])){begun=false;return}if(!begun){ctx.moveTo(x(p[0]),y(p[1]));begun=true}else{if(line.step)ctx.lineTo(x(p[0]),y(prior));ctx.lineTo(x(p[0]),y(p[1]));}prior=p[1]});ctx.stroke()});ctx.setLineDash([]);
 events.forEach(e=>{if(e.t<xmin||e.t>xmax)return;ctx.strokeStyle=c.accent;ctx.setLineDash([3,5]);ctx.beginPath();ctx.moveTo(x(e.t),m.t);ctx.lineTo(x(e.t),m.t+h);ctx.stroke();if(e.label){ctx.fillStyle=c.accent;ctx.textAlign='left';ctx.fillText(e.label,x(e.t)+3,m.t+13)}});ctx.setLineDash([]);
 if(cursor!==null){ctx.strokeStyle=c.text;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(cursor),m.t);ctx.lineTo(x(cursor),m.t+h);ctx.stroke();const line=lines.find(l=>l.color===c.signal)||lines[0];if(line){const nearest=cursorSampling==='bin'?line.points.find(p=>Math.floor(p[0])===Math.floor(cursor)):cursorSampling==='previous'?line.points.reduce((a,b)=>b[0]<=cursor?b:a,line.points[0]):line.points.reduce((a,b)=>Math.abs(b[0]-cursor)<Math.abs(a[0]-cursor)?b:a,line.points[0]);if(nearest&&nearest[1]!==null&&cursor>=line.points[0][0]&&cursor<=line.points[line.points.length-1][0]){ctx.fillStyle=c.surface;ctx.beginPath();ctx.arc(x(cursor),y(nearest[1]),4,0,Math.PI*2);ctx.fill();ctx.strokeStyle=c.signal;ctx.stroke();}}}
 ctx.restore();canvas._plot={xmin,xmax,m,w,h,width,height};
}
function bindResize(el,draw){new ResizeObserver(()=>requestAnimationFrame(draw)).observe(el)}
function stateAt(d,t){if(t<140)return 'Boot / disconnected session';if(t<d.phases[0].t)return 'App Lab / connected idle';if(t<d.phases[1].t)return 'IDLE';if(t<d.phases[2].t)return 'CPU';if(t<d.phases[3].t)return 'NPU / Qwen';if(t<1480)return 'CPU + NPU / Qwen';if(t<1680)return 'Idle after Stop';if(t<1883)return 'Linux stopped / DC present';return 'Power removed'}
function traceLab(el,d){
 let cursor=Number(get(el,'[name="time"]').value),lo=0,hi=1888,timer=null;
 const c=palette(),canvas=get(el,'[data-chart="power"]'),sensor=get(el,'[data-chart="sensor"]'),range=get(el,'[name="time"]');
 function draw(){
 const peak=get(el,'[name="peaks"]').checked;const stops=d.errors.map((e,i)=>({...e,label:'S'+(i+1)}));
 const lines=peak?[{points:d.trace.map(r=>[r[0],r[3]]),color:c.line,width:1}]:[];lines.push({points:d.trace.map(r=>[r[0],r[1]]),color:c.signal,width:1.6});
 plot(canvas,lines,{xmin:lo,xmax:hi,ymin:0,ymax:peak&&lo===0?48:32,xlabel:'recording seconds',ylabel:'DC input / W',cursor,cursorSampling:'previous',events:stops});
 plot(sensor,[{points:d.status.map(s=>[s.t,s.temp]),color:c.accent,step:true}],{xmin:lo,xmax:hi,ymin:28,ymax:47,xlabel:'recording seconds',ylabel:'highest zone / °C',cursor,cursorSampling:'previous',events:stops});
 const r=d.trace[Math.min(d.trace.length-1,Math.max(0,Math.floor(cursor)))],s=d.status.reduce((a,b)=>b.t<=cursor?b:a,d.status[0]);
 write(el,'time',fmt(cursor,0)+' s');write(el,'watts',fmt(r[1])+' W');write(el,'amps',fmt(r[4],3)+' A');write(el,'volts',fmt(r[5])+' V');write(el,'state',stateAt(d,cursor));
 write(el,'sensor',Math.abs(s.t-cursor)<6?fmt(s.temp,1)+' °C / '+s.cpu+'% CPU / '+fmt(s.chunks,1)+' chunks/s':'No contemporaneous app sensor sample');
 const sel=d.trace.filter(r=>r[0]>=lo&&r[0]<hi&&r[1]!==null);write(el,'window',`${lo}-${hi} s / ${fmt(sel.reduce((s,r)=>s+r[1],0)/sel.length)} W mean / ${fmt(sel.reduce((s,r)=>s+r[1],0)/3600,3)} Wh`);
 }
 all(el,'[data-stop]').forEach(btn=>btn.addEventListener('click',e=>{e.preventDefault();if(timer){clearInterval(timer);timer=null;get(el,'[data-play]').textContent='Replay trace'}const i=Number(btn.dataset.stop),event=d.headroom.events[i];lo=Math.floor(event.t-25);hi=Math.min(1480,Math.ceil(event.t+45));cursor=event.t+6;range.min=lo;range.max=hi;range.step='.1';range.value=cursor;const select=get(el,'[name="view"]');all(select,'[data-stop-window]').forEach(x=>x.remove());const option=document.createElement('option');option.dataset.stopWindow='';option.value=lo+','+hi;option.textContent='Stop '+(i+1)+' / close-up';select.append(option);select.value=option.value;all(el,'[data-stop]').forEach(x=>x.setAttribute('aria-current',String(x===btn)));write(el,'stopContext',`Stop ${i+1}: app error at ${fmt(event.t,3)} s; first later positive-output report ${fmt(event.positive_report_delay_s,1)} s afterwards. The gap can begin before the error report.`);get(el,'[data-stop-link]').href=new URL('../../blog/08-ventuno-q-service-stops/index.html?event='+(i+1)+'#event-explorer',base).href;draw()}));
 range.addEventListener('input',()=>{cursor=Number(range.value);draw()});get(el,'[name="peaks"]').addEventListener('change',draw);
 get(el,'[name="view"]').addEventListener('change',e=>{[lo,hi]=e.target.value.split(',').map(Number);cursor=(lo+hi)/2;range.min=lo;range.max=hi;range.value=cursor;draw()});
 canvas.addEventListener('pointermove',e=>{if(e.pointerType==='touch')return;const b=canvas.getBoundingClientRect(),p=canvas._plot;cursor=Math.max(lo,Math.min(hi,p.xmin+(e.clientX-b.left-p.m.l)/p.w*(p.xmax-p.xmin)));range.value=cursor;draw()});
 get(el,'[data-play]').addEventListener('click',e=>{if(timer){clearInterval(timer);timer=null;e.target.textContent='Replay trace';return}e.target.textContent='Pause replay';timer=setInterval(()=>{cursor+=reduced?10:5;if(cursor>hi){cursor=lo;clearInterval(timer);timer=null;e.target.textContent='Replay trace'}range.value=cursor;draw()},100)});
 bindResize(el,draw);draw();
}
async function inrushLab(el){
 const c=palette();let d;
 try{const response=await fetch(new URL('boot-2msps-v1.json',base));if(!response.ok)throw Error('Startup data unavailable');d=await response.json()}catch(error){write(el,'bootTime','Evidence unavailable');return}
 const rows=d.points,slider=get(el,'[name="bootTime"]'),select=get(el,'[name="zoom"]');let cursor=17;
 const channels=[['boot-i',1,-3,12,'recorded current / A',c.accent],['boot-v',2,9,14,'DC input / V',c.signal],['boot-p',3,-35,155,'recorded power / W',c.link]];
 function nearest(t){let lo=0,hi=rows.length-1;while(lo<hi){const m=(lo+hi)>>1;if(rows[m][0]<t)lo=m+1;else hi=m}return lo>0&&Math.abs(rows[lo-1][0]-t)<Math.abs(rows[lo][0]-t)?rows[lo-1]:rows[lo]}
 function draw(){const hi=Number(select.value),r=nearest(cursor),pathR=val(el,'pathR')/1000;slider.max=hi;slider.value=cursor;
 channels.forEach(([key,index,ymin,ymax,label,color])=>{const visible=rows.filter(r=>r[0]>=-5&&r[0]<=hi);plot(get(el,`[data-chart="${key}"]`),[{points:visible.map(r=>[r[0],r[index]]),color}],{xmin:-5,xmax:hi,ymin,ymax,xlabel:'time / µs',ylabel:label,cursor,events:hi<=1000?[{t:4},{t:17},{t:330}]:[],bands:[{start:4,end:11,color:c.accent}],xformat:n=>hi>=5000?fmt(n/1000,hi===5000?1:0)+' ms':fmt(n,0)})});
 write(el,'bootTime',fmt(r[0],1)+' µs');write(el,'bootI',fmt(r[1],3)+' A');write(el,'bootV',fmt(r[2],3)+' V');write(el,'bootP',fmt(r[3],2)+' W');write(el,'bootQ',fmt(r[4],3)+' mC');write(el,'bootE',fmt(r[5],3)+' mJ');write(el,'bootJ',fmt(r[6]*1000,3)+' ×10⁻³ A²s');write(el,'pathR',fmt(pathR*1000,0)+' mΩ');write(el,'pathDrop',fmt(10.62147236*pathR,3)+' V');write(el,'pathHeat',fmt(d.windows['1ms'].i2t_A2s*pathR*1000,3)+' mJ');
 }
 select.addEventListener('change',()=>{cursor=Math.min(cursor,Number(select.value));slider.step=Number(select.value)>1000?'10':'0.5';draw()});slider.addEventListener('input',()=>{cursor=Number(slider.value);draw()});get(el,'[name="pathR"]').addEventListener('input',draw);
 all(el,'[data-boot-event]').forEach(button=>button.addEventListener('click',()=>{cursor=Number(button.dataset.bootEvent);if(cursor>Number(select.value))select.value='600';draw()}));
 channels.forEach(([key])=>get(el,`[data-chart="${key}"]`).addEventListener('pointermove',event=>{if(event.pointerType==='touch')return;const canvas=event.currentTarget,p=canvas._plot;if(!p)return;const box=canvas.getBoundingClientRect();cursor=Math.max(0,Math.min(Number(select.value),p.xmin+(event.clientX-box.left-p.m.l)/p.w*(p.xmax-p.xmin)));draw()}));
 bindResize(el,draw);draw();
}
function thermalLab(el,d){
 let pixels=null,frames=d.thermal.filter(x=>x.run===3),index=Math.max(0,frames.findIndex(x=>x.file==='FLIR0221.jpg')),timer=null;
 const img=get(el,'img'),slider=get(el,'[name="frame"]'),fixed=get(el,'[name="fixed"]'),overlay=get(el,'[name="flirOverlay"]'),cross=get(el,'[data-ir-cross]'),tooltip=get(el,'[data-thermal-tooltip]'),roi=get(el,'[data-reference-roi]');
 fetch(new URL('thermal-pixels.json',base)).then(r=>r.json()).then(x=>{pixels=new Map(x.map(v=>[v.file,v]))}).catch(()=>write(el,'pixel','Pixel data could not be loaded; download the frame radiometric data.'));
 function draw(){const f=frames[index],reference=f.role==='bench-surface-reference';slider.max=frames.length-1;slider.value=index;
 const file=overlay.checked?f.file:fixed.checked?f.file.replace('.jpg',reference?'-reference-fixed.png':'-fixed.png'):f.file.replace('.jpg','-clean.png');img.src=new URL(file,base).href;img.alt=`${f.file}: ${reference?'bench environmental surface reference':'board thermal view'}, ${overlay.checked?'original FLIR annotations':fixed.checked?'fixed-scale radiometric render':'clean radiometric render'}`;
 write(el,'frame',`${index+1} / ${frames.length}`);write(el,'sourcefile',f.file);write(el,'imageRole',reference?'BENCH SURFACE / environmental reference. The board at the right is outside the reference box.':'BOARD VIEW / move the pointer over a component, tap, or use arrow keys to read its native thermal pixel.');
 get(el,'[data-stat-label="maximum"]').textContent=reference?'Camera reference-box maximum':'Whole-frame maximum';get(el,'[data-stat-label="mean"]').textContent=reference?'Camera reference spot':'Whole-frame mean';
 write(el,'irmax',fmt(reference?d.bench_surface_reference.camera_box_max_C:f.max_C,1)+' °C');write(el,'irmean',fmt(reference?d.bench_surface_reference.camera_spot_C:f.mean_C,1)+' °C');
 write(el,'referenceContext',reference?'Reference box: 14.5-17.1 °C; centre spot 15.3 °C in the original FLIR overlay. These describe the bench surface, not the board or a calibrated air temperature. The probe reads independently decoded pixels.':'Temperature is apparent surface temperature under the stored camera settings. Optical edges aid orientation; measurement resolution remains 160 × 120 thermal pixels.');
 write(el,'camera',f.camera_local.replace('T',' '));write(el,'anchor',f.run===3?`~${fmt(f.recording_s,0)} s / recording time`:'Earlier recording / separate time reference');
 if(f.run===3){const phaseSeconds=f.recording_s-d.phases[3].t;write(el,'phase',`Capture context: combined CPU + LLM stress / eight CPU workers and repeated LLM requests. About ${fmt(phaseSeconds,0)} s (${Math.floor(phaseSeconds/60)} min ${Math.round(phaseSeconds%60)} s) after combined-phase entry. Elapsed time is referenced to the camera-aligned recording.`)}else write(el,'phase',`Run ${f.run} / earlier capture. This capture has its own recording time reference.`);
 write(el,'pixel','Move over the image or tap a surface to read its radiometric pixel. Arrow keys also move the probe.');write(el,'probeTemp','-');
 get(el,'[data-colorbar]').hidden=overlay.checked||!fixed.checked;write(el,'scaleMin',reference?'10 °C':'15 °C');write(el,'scaleMid',reference?'17.5 °C':'35 °C');write(el,'scaleMax',reference?'25 °C':'55 °C');
 cross.hidden=true;tooltip.hidden=true;roi.hidden=!(reference&&!overlay.checked&&fixed.checked);get(el,'[data-original]').href=new URL(f.file,base).href;const rawLink=get(el,'[data-radiometric-data]');if(rawLink)rawLink.href=new URL('radiometric/'+f.file.replace('.jpg','.npz'),base).href;
 }
 function selectFile(file,reference=false){get(el,'[name="run"]').value='3';frames=d.thermal.filter(f=>f.run===3);index=frames.findIndex(f=>f.file===file);overlay.checked=false;fixed.checked=reference;draw()}
 slider.addEventListener('input',()=>{index=Number(slider.value);draw()});fixed.addEventListener('change',()=>{if(fixed.checked)overlay.checked=false;draw()});overlay.addEventListener('change',()=>{if(overlay.checked)fixed.checked=false;draw()});
 get(el,'[name="run"]').addEventListener('change',e=>{frames=d.thermal.filter(f=>e.target.value==='all'||f.run===Number(e.target.value));index=0;draw()});
 get(el,'[data-bench-reference]').addEventListener('click',()=>selectFile('FLIR0220.jpg',true));get(el,'[data-full-board]').addEventListener('click',()=>selectFile('FLIR0221.jpg'));get(el,'[data-carrier-detail]').addEventListener('click',()=>selectFile('FLIR0227.jpg'));
 let px=80,py=60;img.tabIndex=0;function probe(x,y){if(!pixels)return;px=Math.min(159,Math.max(0,x));py=Math.min(119,Math.max(0,y));const f=pixels.get(frames[index].file),temperature=f.pixels[py*160+px];write(el,'pixel',`IR pixel (${px}, ${py}) / ${fmt(temperature,1)} °C apparent surface temperature`);write(el,'probeTemp',fmt(temperature,1)+' °C');cross.hidden=false;cross.style.left=((px+.5)/160*100)+'%';cross.style.top=((py+.5)/120*100)+'%';tooltip.hidden=false;const r=img.getBoundingClientRect();tooltip.style.left=Math.max(3,Math.min(r.width-108,(px+.5)/160*r.width+12))+'px';tooltip.style.top=Math.max(3,Math.min(r.height-42,(py+.5)/120*r.height-36))+'px'}
 function point(e){const r=img.getBoundingClientRect();probe(Math.floor((e.clientX-r.left)/r.width*160),Math.floor((e.clientY-r.top)/r.height*120))}img.addEventListener('pointermove',point);img.addEventListener('pointerdown',point);img.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();probe(px+(e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0),py+(e.key==='ArrowDown'?1:e.key==='ArrowUp'?-1:0))}});
 get(el,'[data-play]').addEventListener('click',e=>{if(timer){clearInterval(timer);timer=null;e.target.textContent='Play survey';return}e.target.textContent='Pause survey';timer=setInterval(()=>{index=(index+1)%frames.length;draw()},reduced?1600:900)});draw();
}

function enclosureLab(el,d){
 const c=palette(),s=Object.fromEntries(d.states.map(x=>[x.id,x]));function draw(){const ambient=val(el,'ambient'),extra=val(el,'extra'),watts=s[get(el,'[name="load"]').value].mean_W+extra,grille=get(el,'[name="grille"]').value,fan=get(el,'[name="fan"]').checked,sun=get(el,'[name="sun"]').checked;
 all(el,'input[type="range"]').forEach(x=>write(el,x.name,fmt(Number(x.value),x.name==='extra'?1:0)+(x.name==='ambient'?' °C':' W')));
 const result=window.BlackjackThermal.solve({ambient,watts,grille,fan,sun});write(el,'bay',fmt(result.temperature,1)+' °C');write(el,'heat',fmt(watts,1)+' W');write(el,'flow',fmt(result.airflow,1)+' m³/h');write(el,'margin',fmt(result.margin,1)+' K to 60 °C reference');let lower=0,upper=100;for(let i=0;i<36;i++){const w=(lower+upper)/2;if(window.BlackjackThermal.solve({ambient,watts:w,grille,fan,sun}).temperature>60)upper=w;else lower=w;}write(el,'capacity',fmt((lower+upper)/2,1)+' W / total bay heat excluding solar');
 plot(get(el,'canvas'),[{points:Array.from({length:56},(_,i)=>{const a=i-5;return[a,window.BlackjackThermal.solve({ambient:a,watts,grille,fan,sun}).temperature]}),color:c.signal},{points:[[-5,60],[50,60]],color:c.accent,dash:[5,5]}],{xmin:-5,xmax:50,ymin:0,ymax:Math.max(85,result.temperature+10),xlabel:'outside air / °C',ylabel:'modelled mixed bay air / °C',cursor:ambient});
 write(el,'verdict',result.temperature>60?'Modelled bay air exceeds the 60 °C design reference. Compare ventilation or heat-load options.':'Modelled bay air stays below the 60 °C design reference for the selected workload and cooling configuration.');}
 el.addEventListener('input',draw);bindResize(el,draw);draw();
}
function missionLab(el,d){
 const s=Object.fromEntries(d.states.map(x=>[x.id,x])),powers=[s.idle_connected.mean_W,s.cpu.mean_W,s.llm.mean_W,d.classified.generating.mean_W],names=['idle','cpu','llm','combined'],c=palette();
 const presets={desk:[70,0,30,0],inspect:[20,30,30,20],map:[20,60,0,20],stress:[0,0,0,100]};
 function draw(){const weights=names.map(n=>val(el,n)),sum=weights.reduce((a,b)=>a+b,0);if(!sum){['runtime','range','board','total','nominal','available','current','crate','required','requiredAh','targetRemaining'].forEach(k=>write(el,k,'-'));names.forEach(n=>{write(el,n,'0% of time');get(el,`[data-share="${n}"]`).style.width='0%'});all(el,'[data-charge-cell]').forEach(x=>x.style.opacity='.12');get(el,'[data-download]').disabled=true;plot(get(el,'canvas'),[],{xmin:0,xmax:1,ymin:0,ymax:1,xlabel:'select a workload',ylabel:'no estimate'});write(el,'verdict','Select at least one non-zero time share to calculate a mission.');return}get(el,'[data-download]').disabled=false;
 const board=model.mix(powers,weights),wifi=val(el,'wifi'),extra=val(el,'extras'),drive=val(el,'drive'),duty=val(el,'driveDuty')/100;
 const options={board,extra,drive,driveDuty:duty,radioDelta:wifi,series:3,parallel:val(el,'parallel'),cellAh:val(el,'capacity'),cellV:val(el,'cellV'),usable:val(el,'usable')/100,reserve:val(el,'reserve')/100,efficiency:val(el,'efficiency')/100,bootWh:val(el,'boot')/1000,targetHours:val(el,'target')};
 const b=model.budget(options),uncertainty=val(el,'uncertainty')/100;
 all(el,'input[type="range"]').forEach(x=>{let v=Number(x.value),unit=x.dataset.unit||'';write(el,x.name,fmt(v,x.step==='0.1'?1:0)+unit)});
 names.forEach((n,i)=>{write(el,n,fmt(weights[i]/sum*100,0)+'% of time');const bar=get(el,`[data-share="${n}"]`);bar.style.width=weights[i]/sum*100+'%';bar.title=n+' '+fmt(weights[i]/sum*100,0)+'%'});
 write(el,'board',fmt(board)+' W');write(el,'total',fmt(b.packPower)+' W');write(el,'runtime',fmt(b.hours,1));write(el,'range',`${fmt(b.hours/(1+uncertainty),1)}-${fmt(b.hours/(1-uncertainty),1)} h / selected demand sensitivity`);write(el,'nominal',fmt(b.nominal,1)+' Wh');write(el,'available',fmt(b.available,1)+' Wh');write(el,'current',fmt(b.packCurrent,2)+' A');write(el,'crate',fmt(b.cRate,2)+' C');write(el,'required',fmt(b.requiredWh,1)+' Wh');write(el,'requiredAh',fmt(b.requiredAh,2)+' Ah at '+fmt(3*options.cellV,1)+' V');
 const noRadio=model.budget({...options,radioDelta:0});const remaining=model.remaining(b.available,b.packPower,options.targetHours),fraction=b.available?remaining/b.available:0;write(el,'targetRemaining',fmt(remaining,1)+' Wh / '+fmt(fraction*100,0)+'%');all(el,'[data-charge-cell]').forEach((cell,i)=>{cell.style.opacity=String(i<fraction*10?.95:.12)});
 write(el,'radioImpact',wifi===0?'No independent radio penalty assumed. The base profile already includes the connected session.':`${fmt((noRadio.hours-b.hours)*60,1)} min less than the same mission with no added radio penalty`);
 const scale=Math.max(2,b.hours/(1-uncertainty)*1.1,options.targetHours*1.05),curve=factor=>Array.from({length:101},(_,i)=>{const h=i/100*scale;return[h,model.remaining(b.available,b.packPower,h,factor)]}),points=curve(1);
 plot(get(el,'canvas'),[{points,color:c.signal},{points:curve(1+uncertainty),color:c.accent,dash:[4,4]},{points:curve(1-uncertainty),color:c.link,dash:[4,4]}],{xmin:0,xmax:scale,ymin:0,ymax:Math.max(5,b.available),xlabel:'projected hours',ylabel:'usable energy remaining / Wh',cursor:Math.min(scale,options.targetHours),xformat:n=>fmt(n,1)});
 write(el,'verdict',`Board input ${fmt(board)} W is anchored to measured profiles. Added peripherals (${fmt(extra,1)} W), moving drive (${fmt(drive,1)} W × ${fmt(duty*100,0)}% of time), radio adjustment (${fmt(wifi,1)} W) and energy factors are editable assumptions. Runtime supports energy planning; the supply-path and startup checks are tracked separately.`);
 }
 all(el,'[data-preset]').forEach(btn=>btn.addEventListener('click',()=>{names.forEach((n,i)=>get(el,`[name="${n}"]`).value=presets[btn.dataset.preset][i]);all(el,'[data-preset]').forEach(b=>b.setAttribute('aria-pressed',String(b===btn)));draw()}));
 el.addEventListener('input',draw);get(el,'[data-download]').addEventListener('click',()=>{const inputs=Object.fromEntries(all(el,'input').map(x=>[x.name,Number(x.value)]));const blob=new Blob([JSON.stringify({study:'BJ-STU-005',inputs,assumptions:'Time-share model, measured board profiles; external loads and energy factors assumed.'},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='blackjack-mission-budget.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});bindResize(el,draw);draw();
}
function headroomLab(el,d){
 const c=palette(),select=get(el,'[name="event"]'),slider=get(el,'[name="eventTime"]');let selected=Math.max(0,Math.min(5,(Number(new URLSearchParams(location.search).get('event'))||1)-1)),cursor=0,lo=0,hi=0,timer=null;select.value=String(selected);
 function choose(){const event=d.headroom.events[selected];lo=event.t-25;hi=Math.min(1475,event.t+45);cursor=Math.min(hi,event.t+6);slider.min=lo;slider.max=hi;slider.value=cursor;draw()}
 function draw(){const event=d.headroom.events[selected],options={xmin:lo,xmax:hi,cursor,events:[event],xlabel:'recording seconds',cursorSampling:'previous'};
  plot(get(el,'[data-chart="event-power"]'),[{points:d.trace.map(r=>[r[0],r[1]]),color:c.signal}],{...options,ymin:0,ymax:30,ylabel:'DC input / W'});
  plot(get(el,'[data-chart="event-cpu"]'),[{points:d.status.map(r=>[r.t,r.cpu]),color:c.link,step:true}],{...options,ymin:0,ymax:100,ylabel:'whole-board CPU busy / %'});
  plot(get(el,'[data-chart="event-output"]'),[{points:d.status.map(r=>[r.t,r.chunks]),color:c.accent,step:true}],{...options,ymin:0,ymax:20,ylabel:'reported stream / chunks/s'});
  const p=d.trace[Math.max(0,Math.min(d.trace.length-1,Math.floor(cursor)))],s=[...d.status].reverse().find(x=>x.t<=cursor)||d.status[0];
  write(el,'eventTime',fmt(cursor,1)+' s');write(el,'eventWatts',fmt(p[1])+' W');write(el,'eventCpu',s.cpu+'%');write(el,'eventChunks',fmt(s.chunks,1)+' chunks/s');
  write(el,'console',`[STRESS] t=${String(s.app_s).padStart(4)} s  phase=${s.phase}  cpu=${s.cpu}%  temp_max=${fmt(s.temp,1)} C  llm=${fmt(s.chunks,1)} chunks/s\nReport timestamp: ${fmt(s.t,3)} recording s\nApp HTTP-500 report: ${fmt(event.t,3)} recording s`);
  write(el,'recovery',`First later report with positive output: ${fmt(event.positive_report_delay_s,1)} s after the app error, at the log's reporting resolution.`);
 }
 select.addEventListener('change',()=>{selected=Number(select.value);choose()});slider.addEventListener('input',()=>{cursor=Number(slider.value);draw()});
 get(el,'[data-play]').addEventListener('click',e=>{if(timer){clearInterval(timer);timer=null;e.target.textContent='Replay event';return}cursor=lo;e.target.textContent='Pause event';timer=setInterval(()=>{cursor+=1;if(cursor>hi){cursor=hi;clearInterval(timer);timer=null;e.target.textContent='Replay event'}slider.value=cursor;draw()},reduced?200:100)});
 bindResize(el,draw);choose();
}

async function comparisonLab(el){
 const response=await fetch(new URL('llm-investigation/service-comparison-v1.json',base));
 if(!response.ok)throw Error('Recorded comparison could not be loaded');
 const d=await response.json(),c=palette(),slider=get(el,'[name="comparisonTime"]'),events=get(el,'[name="comparisonEvent"]');
 let cursor=Number(slider.value);
 function sample(trace){
  if(cursor<0||cursor>=trace.duration_s)return null;
  return trace.points[Math.min(trace.points.length-1,Math.floor(cursor))];
 }
 function draw(){
  const axes={xmin:0,xmax:1250,ymin:10,ymax:22,xlabel:'combined-load time / s',ylabel:'DC-IN / W',cursor,cursorSampling:'bin'};
  d.traces.forEach((trace,i)=>plot(get(el,i?'[data-chart="comparison-workaround"]':'[data-chart="comparison-original"]'),[{points:trace.points.map(p=>[p[0],p[1]]),color:c.signal}],{...axes,events:i?[]:d.events.map(e=>({t:e.app_s,label:String(e.number)}))}));
  const values=d.traces.map(sample);
  write(el,'comparisonTime',fmt(cursor,0)+' s');write(el,'comparisonPosition',fmt(cursor,0)+' s');
  write(el,'originalPower',values[0]?fmt(values[0][1])+' W':'Outside recording');
  write(el,'workaroundPower',values[1]?fmt(values[1][1])+' W':'Outside recording');
 }
 slider.addEventListener('input',()=>{cursor=Number(slider.value);events.value='';draw()});
 events.addEventListener('change',()=>{if(events.value==='')return;cursor=Number(events.value);slider.value=cursor;draw()});
 bindResize(el,draw);draw();
}

for(const el of document.querySelectorAll('[data-bench]'))dataPromise.then(d=>{const f={trace:traceLab,inrush:inrushLab,thermal:thermalLab,enclosure:enclosureLab,mission:missionLab,headroom:headroomLab,comparison:comparisonLab}[el.dataset.bench];if(f)return f(el,d)}).catch(error=>{const p=document.createElement('p');p.className='bench-verdict';p.textContent=error.message+'. Static figures and CSV downloads remain available.';el.append(p)});
})();
