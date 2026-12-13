/* Source-derived sensor error budget and incremental OLED-transfer walkthrough. */
(()=>{'use strict';
const NS='http://www.w3.org/2000/svg';
function node(tag,attrs={},text){const e=document.createElementNS(NS,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e}
for(const root of document.querySelectorAll('[data-error-budget]')){
 const q=s=>root.querySelector(s),plot=q('[data-error-plot]');
 function draw(){const v=+q('[data-error-speed]').value,e=+q('[data-error-gyro]').value,b=+q('[data-error-balance]').value/100,W=.37,gyro=e/v,encoder=180/Math.PI*b/W,cross=e/encoder;
 q('[data-error-speed-label]').textContent=v.toFixed(2)+' m/s';q('[data-error-gyro-label]').textContent=e.toFixed(2)+' °/s';q('[data-error-balance-label]').textContent=(b*100).toFixed(2)+'%';q('[data-error-gyro-value]').textContent=gyro.toFixed(3)+' °/m';q('[data-error-encoder-value]').textContent=encoder.toFixed(3)+' °/m';
 q('[data-error-copy]').textContent='At '+v.toFixed(2)+' m/s, these assumed errors give '+gyro.toFixed(3)+' °/m from gyro zero and '+encoder.toFixed(3)+' °/m from side balance. Their crossover is '+cross.toFixed(3)+' m/s'+(cross<.02?' (below the plotted speed range).':cross>.5?' (above the plotted speed range).':'.');
 const width=Math.max(300,Math.round(plot.clientWidth)),height=300,L=53,R=20,T=43,B=43,x=a=>L+Math.log(a/.02)/Math.log(.5/.02)*(width-L-R),y=a=>height-B-Math.log(a/.02)/Math.log(20/.02)*(height-T-B),svg=node('svg',{viewBox:`0 0 ${width} ${height}`,width,height,role:'img','aria-label':'Analytical heading error per metre against speed; logarithmic axes. Orange gyro zero, green encoder balance.'});
 for(const a of[.02,.05,.1,.2,.5])svg.append(node('line',{x1:x(a),x2:x(a),y1:T,y2:height-B,class:'grid'}),node('text',{x:x(a),y:height-B+22,'text-anchor':'middle'},a.toFixed(2)));
 for(const a of[.03,.1,.3,1,3,10])svg.append(node('line',{x1:L,x2:width-R,y1:y(a),y2:y(a),class:'grid'}),node('text',{x:L-8,y:y(a)+4,'text-anchor':'end'},String(a)));
 svg.append(node('text',{x:L,y:17},'Heading error / ° per metre'),node('text',{x:width-R,y:height-3,'text-anchor':'end'},'Speed / m/s'),node('line',{x1:x(.2),x2:x(.2),y1:T,y2:height-B,class:'policy'}),node('text',{x:x(.2)-6,y:36,'text-anchor':'end'},'0.20 gate'));
 const points=Array.from({length:100},(_,i)=>.02*Math.pow(25,i/99));
 svg.append(node('path',{d:points.map((a,i)=>(i?'L':'M')+x(a).toFixed(2)+','+y(e/a).toFixed(2)).join(' '),class:'gyro'}),node('line',{x1:L,x2:width-R,y1:y(encoder),y2:y(encoder),class:'encoder'}),node('line',{x1:x(v),x2:x(v),y1:T,y2:height-B,class:'cursor'}),node('circle',{cx:x(v),cy:y(gyro),r:5,class:'gyro-point'}),node('circle',{cx:x(v),cy:y(encoder),r:5,class:'encoder-point'}));
 const legend=node('g');legend.append(node('text',{x:L+12,y:height-B-13,class:'gyro-key'},'Gyro zero'),node('text',{x:L+110,y:height-B-13,class:'encoder-key'},'Side balance'));svg.append(legend);plot.replaceChildren(svg);
 }
 root.querySelectorAll('input').forEach(e=>e.addEventListener('input',draw));root.querySelectorAll('[data-error-preset]').forEach(button=>button.onclick=()=>{q('[data-error-speed]').value=button.dataset.errorPreset==='slow'?'.05':'.30';q('[data-error-gyro]').value='.10';q('[data-error-balance]').value='.30';draw()});new ResizeObserver(draw).observe(plot);draw();
}

})();

(()=>{'use strict';const asset=new URL('.',document.currentScript.src),NS='http://www.w3.org/2000/svg';
function n(tag,attrs={},text){const e=document.createElementNS(NS,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e}
for(const root of document.querySelectorAll('[data-slow-probe]')){
 const q=s=>root.querySelector(s),slider=q('[data-slow-time]'),button=q('[data-slow-play]');let data,playing=false,visible=false,raf=0,start=0,lastPaint=0;
 function hold(){return data.slow_holds.find(h=>h.direction===q('[data-slow-direction]').value)}
 function current(){const h=hold(),t=+slider.value;let row=h.hold[0],gyro=null;for(const r of h.hold){if(r[0]>t)break;row=r}for(const r of h.gyro_from_host){if(r[0]>t)break;gyro=r}return{h,t,row,gyro}}
 function draw(){if(!data)return;const{h,t,row,gyro}=current(),max=h.hold.at(-1)[0],width=Math.max(300,Math.round(q('[data-slow-plots]').clientWidth)),L=50,R=18,T=29,B=28,H=220,x=v=>L+v/max*(width-L-R);q('[data-slow-time-label]').textContent=t.toFixed(2)+' s';q('[data-slow-heading]').textContent=row[1].toFixed(2)+'°';q('[data-slow-bias]').textContent=(row[2]/1000).toFixed(3)+' °/s';q('[data-slow-restarts]').textContent=String(row[3]);q('[data-slow-packet]').textContent=h.direction[0].toUpperCase()+h.direction.slice(1)+' hold / T1019 packet at '+row[0].toFixed(3)+' s. '+(gyro?'Host-integrated gyro: '+gyro[1].toFixed(3)+'° at '+gyro[0].toFixed(3)+' s.':'The first host gyro sample has not arrived at this cursor time.');
 const events=h.hold.filter((r,i)=>i>0&&r[3]>h.hold[i-1][3]);q('[data-slow-event=restart]').disabled=!events.length;
 const panels=[];for(const kind of['heading','bias']){const low=kind==='heading'?-1.7:-.25,high=-low,y=v=>H-B-(v-low)/(high-low)*(H-T-B),svg=n('svg',{viewBox:`0 0 ${width} ${H}`,width,height:H,role:'img','aria-label':kind==='heading'?'Recorded heading and host-time gyro integration':'Recorded residual gyro-bias estimate'});for(const v of kind==='heading'?[-1.5,0,1.5]:[-.25,0,.25])svg.append(n('line',{x1:L,x2:width-R,y1:y(v),y2:y(v),class:'grid'}),n('text',{x:L-6,y:y(v)+4,'text-anchor':'end'},String(v)));for(const t of[0,5,10,15,max])svg.append(n('text',{x:x(t),y:H-7,'text-anchor':'middle'},t===max?max.toFixed(1):String(t)));svg.append(n('text',{x:L,y:16},kind==='heading'?'Heading / degrees':'Residual bias / °/s'));const path=(rows,index,scale,cls)=>n('path',{d:rows.map((r,i)=>(i?'L':'M')+x(r[0]).toFixed(2)+','+y(r[index]*scale).toFixed(2)).join(' '),class:cls});if(kind==='heading')svg.append(path(h.gyro_from_host,1,1,'raw-gyro'),path(h.hold,1,1,'hold-heading'),n('circle',{cx:x(row[0]),cy:y(row[1]),r:4,class:'hold-point'}));else svg.append(path(h.hold,2,.001,'bias-state'),n('circle',{cx:x(row[0]),cy:y(row[2]/1000),r:4,class:'bias-point'}));for(const e of events)svg.append(n('line',{x1:x(e[0]),x2:x(e[0]),y1:T,y2:H-B,class:'restart'}));svg.append(n('line',{x1:x(t),x2:x(t),y1:T,y2:H-B,class:'cursor'}));panels.push(svg)}q('[data-slow-plots]').replaceChildren(...panels);
 }
 function update(){button.textContent=playing?'Pause recorded hold':'Play recorded hold';button.setAttribute('aria-pressed',String(playing))}
 function stop(){playing=false;cancelAnimationFrame(raf);update()}
 function tick(now){if(!data||!playing||!visible||document.hidden)return;slider.value=String(Math.min(+slider.max,(now-start)/1000));if(now-lastPaint>40){lastPaint=now;draw()}if(+slider.value>=+slider.max){stop();draw();return}raf=requestAnimationFrame(tick)}
 function resume(){cancelAnimationFrame(raf);if(playing&&data&&visible&&!document.hidden){start=performance.now()-(+slider.value)*1000;raf=requestAnimationFrame(tick)}}
 slider.addEventListener('input',()=>{stop();draw()});q('[data-slow-direction]').onchange=()=>{stop();slider.max=String(hold().hold.at(-1)[0]);slider.value='0';draw()};button.onclick=()=>{if(!data)return;playing=!playing;if(playing&&+slider.value>=+slider.max)slider.value='0';update();resume()};root.querySelectorAll('[data-slow-event]').forEach(b=>b.onclick=()=>{stop();const rows=hold().hold;let row=b.dataset.slowEvent==='bias'?rows.reduce((best,r)=>Math.abs(r[2])>Math.abs(best[2])?r:best):rows.find((r,i)=>i>0&&r[3]>rows[i-1][3]);if(row){slider.value=String(row[0]);draw()}});
 new IntersectionObserver(es=>{visible=es[0].isIntersecting;resume()}).observe(root);document.addEventListener('visibilitychange',resume);matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',e=>{if(e.matches)stop()});new ResizeObserver(draw).observe(q('[data-slow-plots]'));fetch(new URL('motion-research-data.json',asset)).then(r=>r.json()).then(d=>{data=d;draw()}).catch(()=>{q('[data-slow-packet]').textContent='Use the static figure and recorded-channel download to inspect these holds.'});
}
})();

(()=>{'use strict';const asset=new URL('.',document.currentScript.src),NS='http://www.w3.org/2000/svg';
function n(tag,attrs={},text){const e=document.createElementNS(NS,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e}
for(const root of document.querySelectorAll('[data-loop-timing]')){
 const q=s=>root.querySelector(s),plot=q('[data-loop-plot]');let data;
 function draw(){if(!data)return;const r=data.windows.find(r=>r.id===q('[data-loop-window]').value),h=r.histogram,log=q('[data-loop-scale]').value==='log';q('[data-loop-mean]').textContent=(r.mean_us/1000).toFixed(3)+' ms';q('[data-loop-median]').textContent='≤ '+(r.median_bin_upper_us/1000).toFixed(2)+' ms';q('[data-loop-p999]').textContent='≤ '+(r.p999_bin_upper_us/1000).toFixed(2)+' ms';q('[data-loop-max]').textContent=(h.max/1000).toFixed(3)+' ms';q('[data-loop-window-copy]').textContent=r.id+': '+h.n.toLocaleString('en-US')+' passes over '+r.sampled_interval_s.toFixed(3)+' s of accumulated intervals. '+data.firmware+'; '+r.label+'.';
 const W=Math.max(300,Math.round(plot.clientWidth)),H=300,L=53,R=17,T=40,B=43,x=a=>L+(a-.5)/5*(W-L-R),y=p=>log?H-B-(Math.log10(Math.max(.001,p))+3)/5*(H-T-B):H-B-p/55*(H-T-B),svg=n('svg',{viewBox:`0 0 ${W} ${H}`,width:W,height:H,role:'img','aria-label':'Measured whole-loop recurrence histogram; percentage of passes in each 250 microsecond bin; '+(log?'logarithmic':'linear')+' percentage axis'});
 for(const a of(log?[.001,.01,.1,1,10,100]:[0,10,20,30,40,50]))svg.append(n('line',{x1:L,x2:W-R,y1:y(a),y2:y(a),class:'grid'}),n('text',{x:L-7,y:y(a)+4,'text-anchor':'end'},String(a)));
 for(const a of[1,2,3,4,5])svg.append(n('text',{x:x(a),y:H-B+21,'text-anchor':'middle'},String(a)));
 h.b.forEach((count,i)=>{if(!count)return;const lo=(h.f+i)*h.w/1000,hi=lo+h.w/1000,pct=count/h.n*100,bar=n('rect',{x:x(lo)+1,y:y(pct),width:Math.max(1,x(hi)-x(lo)-2),height:H-B-y(pct),class:'loop-bin'});bar.append(n('title',{},lo.toFixed(2)+' to '+hi.toFixed(2)+' ms: '+count+' passes / '+pct.toFixed(4)+'%'));svg.append(bar)});
 svg.append(n('text',{x:L,y:17},'Passes per 250 µs bin / %'),n('text',{x:W-R,y:H-3,'text-anchor':'end'},'Whole-loop interval / ms'));plot.replaceChildren(svg);
 }
 root.querySelectorAll('select').forEach(e=>e.onchange=draw);new ResizeObserver(draw).observe(plot);fetch(new URL('loop-timing-windows.json',asset)).then(r=>r.json()).then(d=>{data=d;draw()}).catch(()=>{q('[data-loop-window-copy]').textContent='The numerical table and literal histogram replies remain available below.'});
}
})();

/* Captions remain readable at the viewport width, independently of wide tables. */
(()=>{'use strict';for(const wrap of document.querySelectorAll('.chapter-depth .chapter-table-wrap')){const scroller=wrap.querySelector('.chapter-table'),table=scroller.querySelector('table'),hint=wrap.querySelector('.chapter-table-hint');function update(){const over=table.scrollWidth>scroller.clientWidth+1;hint.hidden=!over;if(over){scroller.tabIndex=0;scroller.setAttribute('role','region');scroller.setAttribute('aria-label','Scrollable data table')}else{scroller.removeAttribute('tabindex');scroller.removeAttribute('role');scroller.removeAttribute('aria-label')}}new ResizeObserver(update).observe(scroller);new ResizeObserver(update).observe(table);update()}})();
