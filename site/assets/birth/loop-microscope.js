/* Source-derived DISPLAY execution walk. Animation time is not firmware time. */
(()=>{'use strict';
const assets=new URL('.',document.currentScript.src),hex=n=>n.toString(16).toUpperCase().padStart(2,'0');
for(const root of document.querySelectorAll('[data-bus-lab]')){
 const q=s=>root.querySelector(s),slider=q('[data-loop-visit]'),play=q('[data-loop-play]'),ctx=q('[data-loop-frame]').getContext('2d');
 let bitmap=null,events=[],waitAt=null,playing=false,visible=false,raf=0,last=0,phase=0;
 function sequence(){
  let done=0;events=[];
  const add=(action,before,after,slice=null)=>events.push({action,before,after,slice,done});
  add('redraw','IDLE','COMPOSE');add('compose','COMPOSE','SEND_ADDRESS');
  for(let i=0;i<32;i++){
   if(waitAt===2+i*2)add('wait','SEND_ADDRESS','SEND_ADDRESS',i);
   add('address','SEND_ADDRESS','SEND_DATA',i);done++;
   if(waitAt===3+i*2)add('wait','SEND_DATA','SEND_DATA',i);
   add('data','SEND_DATA',i===31?'IDLE':'SEND_ADDRESS',i);done++;events.at(-1).done=done;
  }
  // The address entry also includes its completed transfer.
  for(const e of events)if(e.action==='address')e.done++;
  slider.max=String(events.length);
 }
 function selected(){return events[+slider.value-1]}
 function pictureByte(page,col){let byte=0;for(let bit=0;bit<8;bit++)if(bitmap?.[page*8+bit]?.[col]==='#')byte|=1<<bit;return byte}
 function picture(e){
  const complete=Math.floor(e.done/2),canvas=ctx.canvas;ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle=getComputedStyle(root).getPropertyValue('--code-bg');ctx.fillRect(0,0,canvas.width,canvas.height);
  const css=getComputedStyle(root),signal=css.getPropertyValue('--signal'),muted=css.getPropertyValue('--muted'),accent=css.getPropertyValue('--accent');
  for(let y=0;y<32;y++)for(let x=0;x<128;x++)if(bitmap?.[y]?.[x]==='#'){
   const slice=Math.floor(y/8)*8+Math.floor(x/16);ctx.globalAlpha=slice<complete?1:.13;ctx.fillStyle=slice<complete?signal:muted;ctx.fillRect(x*4,y*4,4,4);
  }
  ctx.globalAlpha=1;if(e.slice!==null&&complete<32){ctx.strokeStyle=accent;ctx.lineWidth=2;ctx.strokeRect(e.slice%8*64+1,Math.floor(e.slice/8)*32+1,62,30)}
  q('[data-loop-frame]').setAttribute('aria-label',`${complete} of 32 source-wordmark slices delivered; ${complete*16} of 512 picture bytes. ${e.action==='wait'?'Display state retained while POWER owns the token.':''}`);
 }
 function draw(){
  const e=selected(),n=+slider.value,count=Math.floor(e.done/2)*16,page=e.slice===null?null:Math.floor(e.slice/8),col=e.slice===null?null:e.slice%8*16;
  root.dataset.loopAction=e.action;root.dataset.loopBytes=String(count);root.dataset.loopBefore=e.before;root.dataset.loopAfter=e.after;
  q('[data-loop-position]').textContent=n+' / '+events.length;q('[data-loop-bytes]').textContent=count+' / 512';q('[data-loop-calls]').textContent=String(n);
  q('[data-loop-state]').textContent=e.before+' → '+e.after;
  q('[data-loop-power]').classList.toggle('is-bus-owner',e.action==='wait');q('[data-loop-display]').classList.toggle('is-waiting',e.action==='wait');
  const copy={
   redraw:['Accept the redraw request','Choose the next state','The running display machine observes a redraw request. It selects COMPOSE and returns.','No display bus transaction.','Next eligible display visit: compose the picture in RAM.'],
   compose:['Compose the picture in RAM','Build the framebuffer','The compose step prepares the whole 512-byte framebuffer and resets the slice index. It does not transmit the picture.','No display bus transaction in this step.','Next eligible display visit: set the first page and column range.'],
   address:['Set the page and columns','One address transaction',`Slice ${e.slice+1}: page ${page}, columns ${col}-${col+15}. Commands select this destination before any picture data is sent.`,'180 µs clocked bus time = 8 wire bytes × 9 clocks / 400 kHz.','The state becomes SEND_DATA. Return now; send picture bytes on a later eligible visit.'],
   data:['Send 16 picture bytes','One picture-data transaction',`Slice ${e.slice+1}: 16 framebuffer bytes become one 16 × 8-pixel patch. The slice index advances only after a successful transfer.`,'405 µs clocked bus time = 18 wire bytes × 9 clocks / 400 kHz.',e.after==='IDLE'?'The last slice is delivered. Return to IDLE; a later redraw can start another picture.':'The state becomes SEND_ADDRESS for the next slice. Return to the loop before sending it.'],
   wait:['Return without using the bus','POWER has already taken the token',`DISPLAY cannot take the shared token on this pass. ${e.before} remains ${e.after}; no picture byte or slice index is advanced.`,'0 display bytes on this visit. POWER has its own synchronous transaction.','Return immediately from this display state. Try the same step on a later eligible visit.']
  }[e.action];
  q('[data-loop-action]').textContent=copy[0];q('[data-loop-packet-title]').textContent=copy[1];q('[data-loop-packet-explain]').textContent=copy[2];q('[data-loop-wire]').textContent=copy[3];q('[data-loop-return]').textContent=copy[4];
  let packet='No I2C packet.\nState: '+e.before+' → '+e.after;
  if(e.action==='address')packet='Target  0x3C (7-bit; write)\nControl 00  / commands\nPage    22 '+hex(page)+' '+hex(page)+'\nColumns 21 '+hex(col)+' '+hex(col+15)+'\n8 wire bytes including target';
  if(e.action==='data'){
   const bytes=Array.from({length:16},(_,i)=>hex(pictureByte(page,col+i)));
   packet='Target  0x3C (7-bit; write)\nControl 40  / picture data\n'+bytes.slice(0,8).join(' ')+'\n'+bytes.slice(8).join(' ')+'\n18 wire bytes including target';
  }
  q('[data-loop-packet]').textContent=packet;
  q('[data-loop-explanation]').textContent='Eligible visit '+n+': '+copy[2]+' Motion, heading and calibration managers were called earlier in this pass; each applies its own eligibility and work-period checks.';
  const log=q('[data-loop-log]');log.replaceChildren();events.slice(Math.max(0,n-6),n).forEach((v,i)=>{const li=document.createElement('li');li.textContent='Visit '+(Math.max(0,n-6)+i+1)+' · '+v.before+' → '+v.after+' · '+(v.action==='wait'?'bus held; offset retained':v.action==='address'?'8 wire bytes':v.action==='data'?'18 wire bytes':'RAM / state only');log.append(li)});
  root.querySelectorAll('[data-loop-case]').forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.loopCase==='complete'&&n===events.length)||(b.dataset.loopCase===e.action&&n!==events.length))));
  picture(e);
 }
 function resetPhase(){phase=0;root.querySelectorAll('.chapter-execution-ribbon>div').forEach(e=>e.classList.remove('is-executing'));q('[data-loop-phase]').textContent='Inspecting the return from DISPLAY; the next loop will visit the other managers first.'}
 function stop(){resetPhase();playing=false;cancelAnimationFrame(raf);play.textContent='Play the loop sequence';play.setAttribute('aria-pressed','false')}
 function tick(now){if(!playing||!visible||document.hidden)return;if(now-last>=180){last=now;
  if(+slider.value>=events.length){stop();return}
  const cards=[...root.querySelectorAll('.chapter-execution-ribbon>div')];cards.forEach((card,i)=>card.classList.toggle('is-executing',i===phase));q('[data-loop-phase]').textContent='Next eligible display visit '+(+slider.value+1)+' / call order: '+cards[phase].querySelector('strong').textContent+'.';
  phase++;if(phase===cards.length){phase=0;slider.value=String(+slider.value+1);draw()}
 }raf=requestAnimationFrame(tick)}
 function resume(){cancelAnimationFrame(raf);if(playing&&visible&&!document.hidden){last=performance.now();raf=requestAnimationFrame(tick)}}
 slider.addEventListener('input',()=>{stop();draw()});
 play.onclick=()=>{if(playing){stop();return}if(+slider.value===events.length)slider.value='1';playing=true;play.textContent='Pause the loop sequence';play.setAttribute('aria-pressed','true');draw();resume()};
 q('[data-loop-next]').onclick=()=>{stop();slider.value=String(Math.min(events.length,+slider.value+1));draw()};
 q('[data-loop-restart]').onclick=()=>{stop();waitAt=null;sequence();slider.value='1';draw()};
 function insertWait(){stop();const current=selected();let position=events.indexOf(current)+1;if(waitAt!==null&&position>waitAt)position--;waitAt=Math.min(65,Math.max(2,position));sequence();slider.value=String(waitAt+1);draw()}
 q('[data-loop-insert]').onclick=insertWait;
 root.querySelectorAll('[data-loop-case]').forEach(b=>b.onclick=()=>{stop();waitAt=b.dataset.loopCase==='wait'?19:null;sequence();slider.value=String({compose:2,address:19,data:20,wait:20,complete:66}[b.dataset.loopCase]);draw()});
 new IntersectionObserver(es=>{visible=es[0].isIntersecting;resume()}).observe(root);document.addEventListener('visibilitychange',resume);matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',e=>{if(e.matches)stop()});
 sequence();draw();fetch(new URL('oled-layout-data.json',assets)).then(r=>{if(!r.ok)throw Error('Wordmark asset unavailable');return r.json()}).then(data=>{bitmap=data.icons.blackjack_wordmark_128x32;draw()}).catch(()=>{q('[data-loop-frame-copy]').textContent='The original wordmark could not load; state transitions and byte accounting remain available.'});
}
})();
