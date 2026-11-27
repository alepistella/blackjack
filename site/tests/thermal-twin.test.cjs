const test=require('node:test');const assert=require('node:assert/strict');
const T=require('../assets/thermal-twin/thermal-core.js');const bay=require('../assets/thermal-model.js');
test('coupled PCB and heatsink conserve board power across operating conditions',()=>{
 for(const watts of [5,6.45,15.18,15.53,27])for(const hsFan of [0,.37,1]){const r=T.solve({watts,hsFan,ambient:19});assert.ok(Math.abs(r.balance.residual)<1e-4,JSON.stringify({watts,hsFan,balance:r.balance}));assert.ok(Number.isFinite(r.sensor));assert.ok(Math.abs(r.split.fixed+r.split.som+r.split.buck-watts)<1e-10);}
});
test('ambient translation and stronger cooling preserve the expected physical response',()=>{
 const a=T.solve({watts:15.53,hsFan:.4,ambient:19}).sensor;
 const b=T.solve({watts:15.53,hsFan:.4,ambient:29}).sensor;assert.ok(Math.abs(b-a-10)<1e-8);
 const low=T.solve({watts:15.53,hsFan:0,ambient:19}).sensor;
 const high=T.solve({watts:15.53,hsFan:1,ambient:19}).sensor;assert.ok(high<low);
});
test('covered bay at full exhaust command matches existing BJ-STU-002 solver',()=>{
 for(const grille of ['slots','holes'])for(const sun of [false,true]){const a=T.bay({watts:15.53,ambient:19,grille,sun,fanSpeed:1});const b=bay.solve({watts:15.53,ambient:19,grille,sun,fan:true});assert.ok(Math.abs(a.temperature-b.temperature)<1e-9);}
});
test('invalid or out-of-domain inputs are rejected',()=>{
 for(const inputs of [{watts:0},{watts:NaN},{hsFan:2},{bayFan:-1},{ambient:Infinity},{grille:'unknown'}])assert.throws(()=>T.solve(inputs),RangeError);
});

test('bay scenario envelope preserves passive cooling and monotonic temperature across the complete fan slider',()=>{
 for(const watts of [5,15.53,27])for(const grille of ['slots','holes'])for(const sun of [false,true]){
  let prior=Infinity;const passive=T.bay({watts,grille,sun,fanSpeed:0});
  for(let n=0;n<=100;n++){const r=T.bay({watts,grille,sun,fanSpeed:n/100});assert.ok(Number.isFinite(r.temperature));assert.ok(r.temperature<=prior+1e-9);assert.ok(r.rise<=passive.rise+1e-9);prior=r.temperature;}
  const a=T.bay({watts,grille,sun,fanSpeed:.02}),b=T.bay({watts,grille,sun,fanSpeed:.03});assert.ok(b.temperature<=a.temperature+1e-9);
 }
});
