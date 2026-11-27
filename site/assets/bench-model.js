/* SPDX-License-Identifier: Apache-2.0 | Copyright 2026 Alessandro Pistella */
(function(root){
'use strict';
function positive(v,name,zero=false){if(!Number.isFinite(v)||(zero?v<0:v<=0))throw new RangeError(name);return v;}
function mix(watts,weights){if(watts.length!==weights.length||!watts.length)throw new RangeError('profiles');let sum=0,total=0;weights.forEach((w,i)=>{positive(w,'weight',true);positive(watts[i],'watts',true);sum+=w;total+=w*watts[i]});if(!sum)throw new RangeError('Select some time');return total/sum;}
function budget({board,extra=0,drive=0,driveDuty=0,radioDelta=0,efficiency=1,series=3,parallel=1,cellAh=3.5,cellV=3.6,usable=.85,reserve=.1,bootWh=0,targetHours=2}){
[board,extra,drive,cellAh,cellV,series,parallel,targetHours].forEach((v,i)=>positive(v,'budget'+i,i<3));
if(driveDuty<0||driveDuty>1||efficiency<=0||efficiency>1||usable<=0||usable>1||reserve<0||reserve>=1||!Number.isFinite(radioDelta)||bootWh<0)throw new RangeError('fractions');
const load=board+extra+drive*driveDuty+radioDelta;if(load<=0)throw new RangeError('positive load');
const packPower=load/efficiency, nominal=series*parallel*cellV*cellAh, bootAtPack=bootWh/efficiency, available=Math.max(0,nominal*usable*(1-reserve)-bootAtPack),hours=available/packPower;
return {load,packPower,nominal,available,hours,packCurrent:packPower/(series*cellV),cRate:packPower/nominal,requiredWh:(packPower*targetHours+bootAtPack)/(usable*(1-reserve)),requiredAh:(packPower*targetHours+bootAtPack)/(usable*(1-reserve)*series*cellV)};
}
function remaining(availableWh,powerW,timeHours,demandFactor=1){positive(availableWh,'energy',true);positive(powerW,'power');positive(timeHours,'time',true);positive(demandFactor,'demand');return Math.max(0,availableWh-powerW*demandFactor*timeHours);}
const api={mix,budget,remaining};if(typeof module==='object'&&module.exports)module.exports=api;else root.BlackjackBench=api;
})(globalThis);
