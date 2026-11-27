
(function(){
'use strict';
const T = BlackjackTwin, G = BJ_GEOM, $ = id => document.getElementById(id);
const PRESETS = [
  {id:'idle', name:'Idle', w:6.45, bench:{sensor:'32.0'}},
  {id:'cpu', name:'CPU', w:11.13, bench:{sensor:'up to 39.0'}},
  {id:'llm', name:'LLM', w:12.70, bench:{sensor:'up to 38.8'}},
  {id:'full', name:'Combined baseline', w:15.18, bench:{sensor:'38 to 39, peaks 43.7'}},
  {id:'active', name:'Combined generating', w:15.53, bench:{}},
  {id:'design', name:'25 W design case', w:25, bench:{}}
];
// frames: rover frame of the Fusion assembly (mm, Z up). Board layout frame (Altium) = rover + offset; board top at ZB.
const OX = 95.4, OY = 105.0, ZB = G.meta.board_max[2], HS_TOP = 27.6, HS_BASE = 9;
const SRCID = T.SRC.map(s=>s[0]);
function dec(b64, Type){const s=atob(b64),u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return new Type(u.buffer)}
function expand(g){ // indexed, quantised -> flat triangles with face normals, render axes (x, z, -y)
  const p=dec(g.p,Int16Array), ix=dec(g.i,Uint32Array), k=g.k?dec(g.k,Uint8Array):null, n=ix.length, u=G.meta.unit_mm;
  const P=new Float32Array(n*3), N=new Float32Array(n*3), K=k?new Uint8Array(n):null;
  for(let f=0;f<n;f+=3){
    for(let c=0;c<3;c++){const v=ix[f+c]*3,o=(f+c)*3;P[o]=p[v]*u;P[o+1]=p[v+2]*u;P[o+2]=-p[v+1]*u;if(K)K[f+c]=k[ix[f+c]];}
    const o=f*3,ax=P[o+3]-P[o],ay=P[o+4]-P[o+1],az=P[o+5]-P[o+2],bx=P[o+6]-P[o],by=P[o+7]-P[o+1],bz=P[o+8]-P[o+2];
    let nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;const l=Math.hypot(nx,ny,nz)||1;nx/=l;ny/=l;nz/=l;
    for(let c=0;c<3;c++){N[o+c*3]=nx;N[o+c*3+1]=ny;N[o+c*3+2]=nz;}
  }
  return {P,N,K,n};
}
// ---------- thermal mesh = board field + module block + real parts of the board
const pos=[], nor=[], kind=[], vx=[], vy=[], ve=[];
function quad(a,b,c,d,n,k,e){for(const i of [0,1,2,0,2,3]){const p=[a,b,c,d][i];pos.push(p[0]-OX,ZB+p[2],-(p[1]-OY));nor.push(n[0],n[2],-n[1]);kind.push(k);vx.push(p[0]);vy.push(p[1]);ve.push(e);}}
for(let j=0;j<T.NY;j+=2)for(let i=0;i<T.NX;i+=2){ if(!T.onBoard[j*T.NX+i]) continue; const x=T.X0+i,y=T.Y0+j;
  quad([x,y,.03],[x+2,y,.03],[x+2,y+2,.03],[x,y+2,.03],[0,0,1],0,0); quad([x,y,-2.03],[x,y+2,-2.03],[x+2,y+2,-2.03],[x+2,y,-2.03],[0,0,-1],0,0); }
(function(){const x0=T.MOD.x-T.MOD.w/2,x1=T.MOD.x+T.MOD.w/2,y0=T.MOD.y-T.MOD.d/2,y1=T.MOD.y+T.MOD.d/2,z0=0,z1=5;
  quad([x0,y0,z0],[x0,y0,z1],[x1,y0,z1],[x1,y0,z0],[0,-1,0],4,0);quad([x0,y1,z0],[x1,y1,z0],[x1,y1,z1],[x0,y1,z1],[0,1,0],4,0);
  quad([x0,y0,z0],[x0,y1,z0],[x0,y1,z1],[x0,y0,z1],[-1,0,0],4,0);quad([x1,y0,z0],[x1,y0,z1],[x1,y1,z1],[x1,y1,z0],[1,0,0],4,0);})();
const bp=expand(G.groups.board_parts);
for(let v=0;v<bp.n;v++){const o=v*3,xa=bp.P[o]+OX,ya=-bp.P[o+2]+OY,za=bp.P[o+1]-ZB,k=bp.K[v];
  pos.push(bp.P[o],bp.P[o+1],bp.P[o+2]);nor.push(bp.N[o],bp.N[o+1],bp.N[o+2]);vx.push(xa);vy.push(ya);
  if(k===1){kind.push(1);ve.push(Math.max(0,Math.min(1,(za-HS_BASE)/(HS_TOP-HS_BASE))));}
  else if(k>=10){kind.push(3);ve.push(k-10);}
  else{kind.push(2);ve.push(za<0?0.95:Math.max(0.4,0.97-0.03*za));}}
const NV=pos.length/3, C32=new Float32Array(NV*3);
const rover=expand(G.groups.rover), top=expand(G.groups.top), cover=expand(G.groups.cover), coverHoles=expand(G.groups.cover_holes);
function greys(m,lo,hi,tint){const c=new Float32Array(m.n*3);for(let v=0;v<m.n;v++){const g=lo+(hi-lo)*(m.K?m.K[v]/255:1);c[v*3]=g*tint[0];c[v*3+1]=g*tint[1];c[v*3+2]=g*tint[2];}return c}
// ---------- WebGL
const cv=$('gl'), gl=cv.getContext('webgl',{antialias:true});
if (!gl) { $('twin-fallback').hidden=false; $('stage').hidden=true; return; }
function sh(t,s){const o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);return o}
const prog=gl.createProgram();
gl.attachShader(prog,sh(gl.VERTEX_SHADER,'attribute vec3 p,n,c;uniform mat4 m;varying vec3 vc,vn,vp;void main(){vc=c;vn=n;vp=p;gl_Position=m*vec4(p,1.);}'));
gl.attachShader(prog,sh(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 vc,vn,vp;uniform vec4 clip;uniform float amb,clipOn,alpha;void main(){if(clipOn>.5&&dot(vp,clip.xyz)<clip.w)discard;vec3 n=normalize(vn);float l=amb+(1.-amb)*(.35+.65*abs(dot(n,normalize(vec3(.35,.85,.4)))));gl_FragColor=vec4(vc*l,alpha);}'));
gl.linkProgram(prog);gl.useProgram(prog);
const loc={p:gl.getAttribLocation(prog,'p'),n:gl.getAttribLocation(prog,'n'),c:gl.getAttribLocation(prog,'c'),m:gl.getUniformLocation(prog,'m'),clip:gl.getUniformLocation(prog,'clip'),clipOn:gl.getUniformLocation(prog,'clipOn'),alpha:gl.getUniformLocation(prog,'alpha'),amb:gl.getUniformLocation(prog,'amb')};
for(const a of [loc.p,loc.n,loc.c]) gl.enableVertexAttribArray(a);
function mesh(P,N,C,dyn){const o={count:P.length/3};for(const [k,d,dd] of [['p',P,false],['n',N,false],['c',C,dyn]]){o[k]=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,o[k]);gl.bufferData(gl.ARRAY_BUFFER,d,dd?gl.DYNAMIC_DRAW:gl.STATIC_DRAW);}return o}
function drawMesh(o){for(const k of ['p','n','c']){gl.bindBuffer(gl.ARRAY_BUFFER,o[k]);gl.vertexAttribPointer(loc[k],3,gl.FLOAT,false,0,0);}gl.drawArrays(o.lines?gl.LINES:gl.TRIANGLES,0,o.count)}
const mTherm=mesh(new Float32Array(pos),new Float32Array(nor),C32,true);
const mRover=mesh(rover.P,rover.N,greys(rover,.16,.50,[.95,1,.98])), mTop=mesh(top.P,top.N,greys(top,.18,.52,[.95,1,.98])), mCoverSlots=mesh(cover.P,cover.N,greys(cover,.62,.62,[.96,1,1.02])), mCoverHoles=mesh(coverHoles.P,coverHoles.N,greys(coverHoles,.62,.62,[.96,1,1.02]));
// outline of the cover: boundary edges and edges where the surface turns by more than 25 degrees
function outline(g){
  if(g.e){
    const edge=dec(g.e,Int16Array),P=new Float32Array(edge.length),N=new Float32Array(edge.length),C=new Float32Array(edge.length),u=G.meta.unit_mm;
    for(let i=0;i<edge.length;i+=3){P[i]=edge[i]*u;P[i+1]=edge[i+2]*u;P[i+2]=-edge[i+1]*u;N[i+1]=1;C[i]=.78;C[i+1]=.86;C[i+2]=.83}
    const m=mesh(P,N,C);m.lines=true;return m;
  }
  const p=dec(g.p,Int16Array), ix=dec(g.i,Uint32Array), u=G.meta.unit_mm, id=new Map(), w=new Int32Array(p.length/3), nf=ix.length/3, fn=new Float32Array(nf*3), E=new Map(), out=[];
  for(let v=0;v<w.length;v++){const k=p[v*3]+','+p[v*3+1]+','+p[v*3+2];let i=id.get(k);if(i===undefined){i=v;id.set(k,i)}w[v]=i}
  for(let f=0;f<nf;f++){const a=ix[f*3]*3,b=ix[f*3+1]*3,c=ix[f*3+2]*3,ax=p[b]-p[a],ay=p[b+1]-p[a+1],az=p[b+2]-p[a+2],bx=p[c]-p[a],by=p[c+1]-p[a+1],bz=p[c+2]-p[a+2];
    let nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;const l=Math.hypot(nx,ny,nz)||1;fn[f*3]=nx/l;fn[f*3+1]=ny/l;fn[f*3+2]=nz/l;
    for(let e=0;e<3;e++){const i=w[ix[f*3+e]],j=w[ix[f*3+(e+1)%3]];if(i===j)continue;const k=i<j?i+'_'+j:j+'_'+i;const r=E.get(k);if(r)r.push(f);else E.set(k,[f])}}
  for(const [k,fs] of E){let keep=fs.length!==2;if(!keep){const a=fs[0]*3,b=fs[1]*3;keep=fn[a]*fn[b]+fn[a+1]*fn[b+1]+fn[a+2]*fn[b+2]<0.906}
    if(keep){const [i,j]=k.split('_').map(Number);out.push(p[i*3]*u,p[i*3+2]*u,-p[i*3+1]*u,p[j*3]*u,p[j*3+2]*u,-p[j*3+1]*u)}}
  const P=new Float32Array(out),N=new Float32Array(out.length),C=new Float32Array(out.length);for(let i=0;i<out.length;i+=3){N[i+1]=1;C[i]=.78;C[i+1]=.86;C[i+2]=.83}
  const m=mesh(P,N,C);m.lines=true;return m}
const mEdgesSlots=outline(G.groups.cover), mEdgesHoles=outline(G.groups.cover_holes);
gl.enable(gl.DEPTH_TEST);gl.clearColor(0.043,0.059,0.051,1);
// ---------- camera (render axes: x = rover x, y = up, z = -rover y)
const cam={yaw:2.2,pitch:0.5,dist:1000,tx:0,ty:5,tz:0};
const VIEWS={iso:{yaw:2.2,pitch:0.5,dist:1000,tx:0,ty:5,tz:0},board:{yaw:2.35,pitch:0.72,dist:410,tx:-20,ty:24,tz:0},top:{yaw:Math.PI,pitch:1.5607,dist:330,tx:-20,ty:20,tz:0},side:{yaw:Math.PI,pitch:0.13,dist:210,tx:-20,ty:28,tz:-28}};
let M=new Float32Array(16), eye=[0,0,0];
function mul(a,b){const o=new Float32Array(16);for(let r=0;r<4;r++)for(let c=0;c<4;c++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+r]*b[c*4+k];o[c*4+r]=s}return o}
function matrices(){
  const w=cv.clientWidth,h=cv.clientHeight,dpr=Math.min(2,window.devicePixelRatio||1);
  if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr)}
  gl.viewport(0,0,cv.width,cv.height);
  const cp=Math.cos(cam.pitch),sp=Math.sin(cam.pitch);
  eye=[cam.tx+cam.dist*cp*Math.cos(cam.yaw),cam.ty+cam.dist*sp,cam.tz+cam.dist*cp*Math.sin(cam.yaw)];
  let f=[cam.tx-eye[0],cam.ty-eye[1],cam.tz-eye[2]];const fl=Math.hypot(...f);f=f.map(v=>v/fl);
  let up=[0,1,0]; if(Math.abs(f[1])>0.999) up=[-Math.cos(cam.yaw),0,-Math.sin(cam.yaw)];
  let s=[f[1]*up[2]-f[2]*up[1],f[2]*up[0]-f[0]*up[2],f[0]*up[1]-f[1]*up[0]];const sl=Math.hypot(...s);s=s.map(v=>v/sl);
  const u=[s[1]*f[2]-s[2]*f[1],s[2]*f[0]-s[0]*f[2],s[0]*f[1]-s[1]*f[0]];
  const V=new Float32Array([s[0],u[0],-f[0],0,s[1],u[1],-f[1],0,s[2],u[2],-f[2],0,-(s[0]*eye[0]+s[1]*eye[1]+s[2]*eye[2]),-(u[0]*eye[0]+u[1]*eye[1]+u[2]*eye[2]),f[0]*eye[0]+f[1]*eye[1]+f[2]*eye[2],1]);
  const fov=30*Math.PI/180,t=1/Math.tan(fov/2),a=w/h,n=20,fa=3000;
  const Pm=new Float32Array([t/a,0,0,0,0,t,0,0,0,0,(fa+n)/(n-fa),-1,0,0,2*fa*n/(n-fa),0]);
  M=mul(Pm,V); return {w,h,f,s,u,t,a};
}
// project a point given in the board layout frame (x, y, height above the board top)
function project(x,y,z,w,h){const p=[x-OX,ZB+z,-(y-OY)];const X=M[0]*p[0]+M[4]*p[1]+M[8]*p[2]+M[12],Y=M[1]*p[0]+M[5]*p[1]+M[9]*p[2]+M[13],W=M[3]*p[0]+M[7]*p[1]+M[11]*p[2]+M[15];return [(X/W*.5+.5)*w,(1-(Y/W*.5+.5))*h,W]}
// ---------- colours
const STOPS=[[0,0,4],[31,12,72],[85,15,109],[136,34,106],[186,54,85],[227,89,51],[249,140,10],[249,201,50],[252,255,164]];
let lo=15,hi=55;
function colour(t,out,o){let v=(t-lo)/(hi-lo);v=v<0?0:v>1?1:v;const x=v*(STOPS.length-1),i=Math.min(STOPS.length-2,Math.floor(x)),f=x-i,a=STOPS[i],b=STOPS[i+1];out[o]=(a[0]+(b[0]-a[0])*f)/255;out[o+1]=(a[1]+(b[1]-a[1])*f)/255;out[o+2]=(a[2]+(b[2]-a[2])*f)/255}
function legend(){const g=[];for(let i=STOPS.length-1;i>=0;i--)g.push('rgb('+STOPS[i].join(',')+')');$('bar').style.background='linear-gradient('+g.join(',')+')';const n=5,t=[];for(let i=n-1;i>=0;i--)t.push('<span>'+Math.round(lo+(hi-lo)*i/(n-1))+' °C</span>');$('ticks').innerHTML=t.join('')}
// ---------- model state
let R=null, fanUsed=0, tip=1;
function bilin(F,nx,ny,x,y){x=Math.max(0,Math.min(nx-1.001,x-.5));y=Math.max(0,Math.min(ny-1.001,y-.5));const i=Math.floor(x),j=Math.floor(y),fx=x-i,fy=y-j,k=j*nx+i;return (F[k]*(1-fx)+F[k+1]*fx)*(1-fy)+(F[k+nx]*(1-fx)+F[k+nx+1]*fx)*fy}
const boardT=(x,y)=>bilin(R.Tp,T.NX,T.NY,x-T.X0,y-T.Y0), hsT=(x,y)=>bilin(R.Th,T.HNX,T.HNY,x-T.HS.x0,y-T.HS.y0);
function vertexT(v){const k=kind[v],x=vx[v],y=vy[v],e=ve[v];
  if(k===0) return boardT(x,y);
  if(k===1) return R.air+(hsT(x,y)-R.air)*(1-(1-tip)*e);
  if(k===2) return R.air+(boardT(x,y)-R.air)*e;
  if(k===3) return R.parts[SRCID[e]];
  return R.module;}
function inputs(){return {watts:+$('watts').value,ambient:+$('amb').value,cover:$('cover').checked,grille:$('grille').value,bayFan:+$('bayfan').value/100,sun:$('sun').checked,extra:+$('extra').value}}
function compute(){
  const o=inputs();
  if($('auto').checked){ let a=0,b=1; o.hsFan=0; let r=T.solve(o);
    if(r.sensor>38.5){ o.hsFan=1; r=T.solve(o); if(r.sensor<38.5){ for(let i=0;i<8;i++){o.hsFan=(a+b)/2; r=T.solve(o); if(r.sensor>38.5)a=o.hsFan; else b=o.hsFan;} } }
    fanUsed=o.hsFan; $('fan').value=Math.round(fanUsed*100); R=T.solve(o);
  } else { fanUsed=+$('fan').value/100; o.hsFan=fanUsed; R=T.solve(o); }
  if($('scale').value==='auto'){lo=Math.floor(R.air);hi=Math.ceil(Math.max(R.hot,R.converters,R.u24,R.u34,lo+5))}
  legend();
  tip=0.92-0.30*Math.pow(fanUsed,0.8);            // fin tip excess over base excess, drawing aid
  for(let v=0;v<NV;v++) colour(vertexT(v),C32,v*3);
  gl.bindBuffer(gl.ARRAY_BUFFER,mTherm.c);gl.bufferSubData(gl.ARRAY_BUFFER,0,C32);
  readout(o); draw();
}
const f1=v=>v.toFixed(1);
function readout(o){
  $('o_watts').textContent=o.watts.toFixed(2)+' W'; $('o_fan').textContent=Math.round(fanUsed*100)+' %'+($('auto').checked?' assumed control':''); $('o_amb').textContent=f1(o.ambient)+' °C';
  $('o_bay').textContent=Math.round(o.bayFan*100)+' %'; $('o_extra').textContent=f1(o.extra)+' W'; $('l_amb').firstChild.textContent=o.cover?'Outside air ':'Room air ';
  $('o_cut').textContent=($('cutaxis').value==='x'||$('cutaxis').value==='y')?(+$('cut').value)+' mm':'';
  const pr=PRESETS.find(p=>Math.abs(p.w-o.watts)<0.02), bench=(pr&&!o.cover&&Math.abs(o.ambient-19)<0.01&&$('auto').checked)?pr.bench:{};
  document.querySelectorAll('#presets button').forEach(b=>b.setAttribute('aria-pressed',String(pr&&b.dataset.id===pr.id)));
  const openHot=Math.max(R.u24,R.u34);
  const rows=[['Module-zone proxy',R.sensor,bench.sensor],['Converters beside the module',R.converters,bench.conv],['Hottest chip, open half (U24, U34)',openHot,bench.open],['Heatsink base, mean',R.hsMean,null],[o.cover?'Air in the bay':'Air around the board',R.air,o.cover?'not measured':(Math.abs(o.ambient-19)<0.01?'about 19':'')]];
  $('res').innerHTML=rows.map(r=>'<tr><td>'+r[0]+'</td><td class="n">'+f1(r[1])+' °C</td><td class="m">'+(r[2]||'')+'</td></tr>').join('');
  const sp=R.split;
  $('twin-air').textContent=f1(R.air)+' °C'; $('twin-zone').textContent=f1(R.sensor)+' °C'; $('twin-hot').textContent=f1(R.converters)+' °C'; $('twin-balance').textContent=Math.abs(R.balance.residual).toFixed(5)+' W';
  $('geomnote').textContent=$('grille').value==='slots'?'Cover: original folded Fusion STEP v0.32 / seven-slot grille B.':'Cover: original 37-hole grille B / comparison configuration.';
  $('twin-state').textContent=(o.cover?'Covered bay / extrapolated configuration':'Open-board scenario')+' · '+(o.watts<6.45||o.watts>15.53?'Power extrapolation':'Within measured power range')+' · '+($('auto').checked?'Assumed 38.5 °C control':'Manual heatsink fan');
  const limit=60, margin=limit-R.air, notice=$('twin-limit-status');
  notice.hidden=margin>=5;
  notice.dataset.level=margin<0?'danger':'warning';
  $('twin-limit-shape').setAttribute('d','M10.3 4a2 2 0 0 1 3.4 0l8 13.9a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3Z');
  $('twin-limit-title').textContent=margin<0?'Board-air limit exceeded':margin===0?'Board-air limit reached':'Approaching board-air limit';
  $('twin-limit-detail').textContent=f1(R.air)+' °C / '+f1(Math.abs(margin))+' °C '+(margin<0?'above':'below')+' the 60 °C board-air limit.';
  $('twin-limit-button').setAttribute('aria-label',$('twin-limit-title').textContent+'. '+$('twin-limit-detail').textContent);
  const hottest=Math.max(R.hot,R.sensor,R.converters,R.u24,R.u34);
  $('twin-warning').hidden=!(hottest>hi);
  $('twin-warning').textContent='Values exceed the colour scale. '+($('scale').value==='15,55'&&hottest<=85?'Select 15-85 °C or automatic range.':'Select automatic range.');
  $('flow').innerHTML='Assumed power allocation: module '+f1(sp.som)+' W; converters '+f1(sp.buck)+' W; carrier and remainder '+f1(sp.fixed)+' W. Net rejection: heatsink '+f1(R.balance.heatsinkToAir)+' W; PCB to air '+f1(R.balance.boardToAir)+' W.'+(R.bay?' Bay air '+f1(R.bay.temperature)+' °C with '+f1(R.bay.airflow)+' m³/h through the cover.':'')+(R.sensor>38.6&&$('auto').checked?' The heatsink fan command is at 100%; the modelled module-zone temperature exceeds the assumed control target.':'');
}
// ---------- tags
const TAGS=[['Zone proxy',()=>R.sensor,T.MOD.x,T.MOD.y,HS_TOP,0,()=>true],['Converters',()=>R.converters,33,132,3,0,()=>true],['U24',()=>R.u24,100,58.2,1,0,()=>true],['U34',()=>R.u34,67,58.2,1,22,()=>true],['Bay air',()=>R.air,150,60,26,0,()=>$('cover').checked]];
const tagEls=TAGS.map(t=>{const d=document.createElement('div');d.className='tag'+(t[5]?' far':'');$('tags').appendChild(d);return d});
function draw(){
  const views=document.querySelector('.twin-app .views');
  $('twin-limit-status').style.top=(views.offsetTop+views.offsetHeight+14)+'px';
  const slots=$('grille').value==='slots', mCover=slots?mCoverSlots:mCoverHoles, mEdges=slots?mEdgesSlots:mEdgesHoles;
  const {w,h}=matrices(); gl.uniformMatrix4fv(loc.m,false,M); gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.uniform1f(loc.clipOn,0); gl.uniform1f(loc.alpha,1); gl.uniform1f(loc.amb,0.72); drawMesh(mTherm);
  gl.uniform1f(loc.amb,0.25);
  if($('rover').checked) drawMesh(mRover);
  if($('cover').checked){
    const mode=$('cutaxis').value, c=+$('cut').value;
    if(mode==='ghost'){
      gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
      gl.uniform1f(loc.alpha,0.07);drawMesh(mCover);if($('rover').checked){gl.uniform1f(loc.alpha,0.10);drawMesh(mTop);}
      gl.uniform1f(loc.alpha,0.75);gl.uniform1f(loc.amb,1);drawMesh(mEdges);
      gl.depthMask(true);gl.disable(gl.BLEND);gl.uniform1f(loc.alpha,1);
    } else {
      // section: rover x = render x, rover y = -render z; the part with coordinate below the cut is removed
      if(mode==='x'){gl.uniform1f(loc.clipOn,1);gl.uniform4f(loc.clip,1,0,0,c);} else if(mode==='y'){gl.uniform1f(loc.clipOn,1);gl.uniform4f(loc.clip,0,0,-1,c);}
      drawMesh(mCover); if($('rover').checked) drawMesh(mTop);
      gl.uniform1f(loc.clipOn,0);
    }
  }
  if(!R) return;
  const placed=[];
  TAGS.forEach((t,i)=>{const el=tagEls[i];if(!t[6]()||($('cover').checked&&$('cutaxis').value==='solid'&&i<4)){el.style.display='none';return}const p=project(t[2],t[3],t[4]+2,w,h);if(p[2]<=0||p[0]<40||p[0]>w-90||p[1]<34){el.style.display='none';return}
    const txt=t[0]+' <b>'+f1(t[1]())+' °C</b>', bw=(t[0].length+9)*7+14; let top=p[1]-14, lift=0;
    for(let n=0;n<6&&placed.some(q=>Math.abs(q[0]-p[0])<(q[2]+bw)/2&&Math.abs(q[1]-top)<22);n++){top-=22;lift+=22}
    const viewsBottom=document.querySelector('.views').getBoundingClientRect().bottom-cv.getBoundingClientRect().top;
    if(top-24<viewsBottom+8){el.style.display='none';return}
    placed.push([p[0],top,bw]);el.style.display='';el.style.left=p[0]+'px';el.style.top=top+'px';el.style.setProperty('--stem',(14+lift)+'px');el.innerHTML=txt});
}
// ---------- interaction
$('zoom-in').addEventListener('click',()=>{cam.dist=Math.max(90,cam.dist*.85);draw()});
$('zoom-out').addEventListener('click',()=>{cam.dist=Math.min(1200,cam.dist/ .85);draw()});
$('twin-fullscreen').addEventListener('click',()=>{if(document.fullscreenElement)document.exitFullscreen();else $('stage').requestFullscreen?.()});
cv.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','Home'].includes(e.key))return;e.preventDefault();if(e.key==='Home'){setView('board');return}if(e.key==='ArrowLeft')cam.yaw-=.12;if(e.key==='ArrowRight')cam.yaw+=.12;if(e.key==='ArrowUp')cam.pitch=Math.min(1.56,cam.pitch+.08);if(e.key==='ArrowDown')cam.pitch=Math.max(.03,cam.pitch-.08);if(e.key==='+')cam.dist=Math.max(90,cam.dist*.85);if(e.key==='-')cam.dist=Math.min(1200,cam.dist/ .85);draw()});
$('twin-export').addEventListener('click',()=>{const data={model:T.version,geometry:($('grille').value==='slots'?'Fusion assembly / original folded BJ-P02 STEP v0.32, seven slots':'Fusion assembly / original 37-hole grille B'),inputs:{...inputs(),hsFan:fanUsed},automaticFan:$('auto').checked,results:{air_C:R.air,moduleZoneProxy_C:R.sensor,converters_C:R.converters,usb_C:R.u24,pcie_C:R.u34,powerSplit_W:R.split,balance_W:R.balance},status:'Steady-state reduced-order estimate; not a board measurement or CFD result'};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='blackjack-thermal-scenario.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});

let drag=null;
cv.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,startX:e.clientX,startY:e.clientY};cv.setPointerCapture(e.pointerId);$('probe').style.display='none'});
cv.addEventListener('pointerup',e=>{const tap=drag&&Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<7;drag=null;if(tap)probeAt(e)});
cv.addEventListener('pointercancel',()=>{drag=null});
cv.addEventListener('pointermove',e=>{
  if(drag){cam.yaw+=(e.clientX-drag.x)*0.008;cam.pitch=Math.max(0.03,Math.min(1.5607,cam.pitch+(e.clientY-drag.y)*0.006));drag={...drag,x:e.clientX,y:e.clientY};setView(null);draw();return}
  probeAt(e);
});
function probeAt(e){
  const r=cv.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top,c=matrices();
  const nx=(mx/c.w*2-1)*c.a/c.t, ny=(1-my/c.h*2)/c.t, d=[c.f[0]+c.s[0]*nx+c.u[0]*ny,c.f[1]+c.s[1]*nx+c.u[1]*ny,c.f[2]+c.s[2]*nx+c.u[2]*ny];
  const hit=z=>{const k=(ZB+z-eye[1])/d[1];if(!(k>0))return null;return [eye[0]+k*d[0]+OX,OY-(eye[2]+k*d[2])]};
  let txt=null,p=hit(HS_TOP);
  if(p&&p[0]>T.HS.x0&&p[0]<T.HS.x1&&p[1]>T.HS.y0&&p[1]<T.HS.y1) txt='Illustrative fin field '+f1(R.air+(hsT(p[0],p[1])-R.air)*tip)+' °C';
  else{p=hit(0);if(p&&p[0]>T.X0&&p[0]<T.X0+T.NX&&p[1]>T.Y0&&p[1]<T.Y0+T.NY&&T.onBoard[Math.floor(p[1]-T.Y0)*T.NX+Math.floor(p[0]-T.X0)]) txt='Model PCB '+f1(boardT(p[0],p[1]))+' °C';}
  const pb=$('probe'); if(txt){pb.textContent=txt;pb.style.display='block';pb.style.left=Math.min(c.w-150,mx+14)+'px';pb.style.top=(my+14)+'px'}else pb.style.display='none';
}
cv.addEventListener('pointerleave',()=>{$('probe').style.display='none'});
cv.addEventListener('wheel',e=>{e.preventDefault();cam.dist=Math.max(90,Math.min(1200,cam.dist*(1+Math.sign(e.deltaY)*0.08)));draw()},{passive:false});
function setView(name){document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===name)));if(name){Object.assign(cam,VIEWS[name]);draw()}}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>setView(b.dataset.view)));
$('presets').innerHTML=PRESETS.map(p=>'<button data-id="'+p.id+'">'+p.name+' '+p.w+' W</button>').join('');
$('presets').addEventListener('click',e=>{const p=PRESETS.find(p=>p.id===e.target.dataset.id);if(p){$('watts').value=p.w;compute()}});
for(const id of ['watts','amb','bayfan','extra']) $(id).addEventListener('input',compute);
for(const id of ['grille','sun']) $(id).addEventListener('change',compute);
$('fan').addEventListener('input',()=>{$('auto').checked=false;compute()});
$('auto').addEventListener('change',compute);
$('cover').addEventListener('change',()=>{$('coverbox').hidden=!$('cover').checked;compute()});
$('rover').addEventListener('change',draw);
$('cut').addEventListener('input',()=>{readout(inputs());draw()});
$('cutaxis').addEventListener('change',()=>{const a=$('cutaxis').value;$('cut').disabled=!(a==='x'||a==='y');$('cut').value=a==='x'?-20:0;readout(inputs());draw()});
$('scale').addEventListener('change',()=>{if($('scale').value!=='auto')[lo,hi]=$('scale').value.split(',').map(Number);compute()});
new ResizeObserver(()=>draw()).observe($('stage'));
cv.addEventListener('webglcontextlost',e=>{e.preventDefault();$('twin-loading').textContent='3D context lost. Reload to restore the viewer.';$('twin-loading').hidden=false});

[lo,hi]=$('scale').value.split(',').map(Number); legend(); setView('board'); compute();
$('twin-loading').hidden=true;
window.__twin={cam,draw,compute,setView,get R(){return R}};
})();
