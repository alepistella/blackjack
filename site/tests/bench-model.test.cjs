const {test}=require('node:test');
const assert=require('node:assert/strict');
const {mix,budget,remaining}=require('../assets/bench-model.js');
test('time-share weights normalise without double-counting the idle component',()=>{
 assert.equal(mix([6,12],[1,1]),9);assert.equal(mix([6,12],[10,10]),9);
 assert.equal(mix([6,12,15],[0,0,100]),15);assert.throws(()=>mix([6,12],[0,0]),RangeError);
});
test('series cells add voltage; parallel strings add amp-hours, energy and runtime',()=>{
 const o={board:9,series:3,parallel:1,cellAh:3.5,cellV:3.6,usable:1,reserve:0};
 const a=budget(o),b=budget({...o,parallel:2});
 assert.ok(Math.abs(a.nominal-37.8)<1e-10);assert.ok(Math.abs(b.hours-2*a.hours)<1e-10);
 assert.ok(Math.abs(a.cRate-a.packCurrent/3.5)<1e-10);
});
test('losses and startup apply once; target energy reconstructs target endurance',()=>{
 const o={board:10,extra:2,drive:20,driveDuty:.25,radioDelta:.5,efficiency:.9,usable:.85,reserve:.1,bootWh:.11,targetHours:3};
 const a=budget(o);assert.ok(Math.abs(a.packPower-17.5/.9)<1e-10);
 const b=budget({...o,cellAh:a.requiredAh});assert.ok(Math.abs(b.hours-3)<1e-10);
 assert.ok(budget({...o,radioDelta:0}).hours>a.hours);
});
test('invalid fractions and negative/zero useful loads are rejected',()=>{
 assert.throws(()=>budget({board:10,efficiency:0}),RangeError);
 assert.throws(()=>budget({board:10,reserve:1}),RangeError);
 assert.throws(()=>budget({board:0,radioDelta:0}),RangeError);
 assert.throws(()=>mix([5,10],[1,-1]),RangeError);
});

test('DC-IN startup energy crosses external path efficiency exactly once',()=>{
 const b=budget({board:10,efficiency:.8,series:3,parallel:1,cellAh:3.5,cellV:3.6,usable:1,reserve:0,bootWh:.4});
 assert.ok(Math.abs(b.available-(37.8-.4/.8))<1e-10);
 assert.ok(Math.abs(b.packPower-10/.8)<1e-10);
});
test('optimistic 40 percent demand curve retains energy at the old cropped horizon',()=>{
 const e=100,p=20,nominal=e/p;
 assert.ok(remaining(e,p,nominal*1.35,.6)>0);
 assert.ok(Math.abs(remaining(e,p,nominal*1.35,.6)-19)<1e-10);
 assert.equal(remaining(e,p,nominal/.6,.6),0);
 assert.equal(remaining(e,p,nominal*2),0);
});
