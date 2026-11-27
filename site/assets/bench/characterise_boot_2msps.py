from pathlib import Path
import json,hashlib,csv
import numpy as np
from pyjls import Reader
B=Path(__file__).resolve().parents[1];f=B/'originals/raw/joulescope/20261125_232147_2611_BOOT_2MHZ.jls';out=B/'processed/boot-2msps-2026-11-26';out.mkdir(exist_ok=True)
with Reader(str(f)) as r:
 sig={s.name:s for s in r.signals.values() if s.sample_rate};fs=sig['current'].sample_rate;assert fs==2_000_000
 sec=r.fsr(sig['current'].signal_id,2*fs,fs);on=2*fs+int(np.flatnonzero(sec>.02)[0]);left=on-400;right=on+int(.1*fs)
 data={k:r.fsr(sig[k].signal_id,left,right-left).astype('float64') for k in ['current','voltage','power']}
 off=sig['current'].sample_id_offset-sig['current_range'].sample_id_offset;data['range']=r.fsr(sig['current_range'].signal_id,left+off,right-left)
 pre=data['voltage'][:400];t=(np.arange(right-left)-400)/fs;I=data['current'];V=data['voltage'];P=data['power'];valid=np.isfinite(I)&np.isfinite(V);assert valid.all()
 def bands(mask):
  edges=np.diff(np.r_[False,mask,False].astype(int));a=np.flatnonzero(edges==1);b=np.flatnonzero(edges==-1)
  return [{'start_us':float(t[x]*1e6),'end_us':float((t[y-1]+1/fs)*1e6),'duration_us':float((y-x)/fs*1e6),'extreme_A':float(I[x:y].max() if I[x:y].mean()>0 else I[x:y].min())} for x,y in zip(a,b)]
 metrics={'source':str(f.relative_to(B)),'sample_rate_Hz':fs,'sample_period_us':1e6/fs,'onset_definition':'first current sample above 20 mA','onset_file_s':on/fs,'window_start_us':-200,'pretrigger_voltage_median_V':float(np.median(pre)),'current_range_codes':np.unique(data['range']).tolist(),'windows':{}}
 for ms in [.01,.02,.05,.1,.5,1,5,10,50,100]:
  sel=(t>=0)&(t<ms/1000);a=I[sel];v=V[sel];p=P[sel];ix=np.flatnonzero(sel)
  metrics['windows'][str(ms)+'ms']={'samples':len(a),'I_max_A':float(a.max()),'I_peak_us':float(t[ix[np.argmax(a)]]*1e6),'I_min_A':float(a.min()),'I_min_us':float(t[ix[np.argmin(a)]]*1e6),'V_min_V':float(v.min()),'V_min_us':float(t[ix[np.argmin(v)]]*1e6),'V_max_V':float(v.max()),'P_max_W':float(p.max()),'P_min_W':float(p.min()),'net_charge_mC':float(a.sum()/fs*1000),'positive_charge_mC':float(np.maximum(a,0).sum()/fs*1000),'reverse_charge_uC':float(-np.minimum(a,0).sum()/fs*1e6),'energy_mJ':float(p.sum()/fs*1000),'i2t_A2s':float((a*a).sum()/fs),'above_1A_us':float((a>1).sum()/fs*1e6),'above_2A_us':float((a>2).sum()/fs*1e6),'above_3A_us':float((a>3).sum()/fs*1e6),'above_5A_us':float((a>5).sum()/fs*1e6),'above_10A_us':float((a>10).sum()/fs*1e6)}
 first=t<.005
 metrics['positive_pulses_above_1A']=bands((I>1)&first);metrics['reverse_pulses_below_minus_0_1A']=bands((I<-.1)&first);metrics['range_edge_samples']=bands((I>=10.5)&first)
 metrics['source_identity']={'bytes':f.stat().st_size,'sha256_from_manifest':'See original source manifest; raw file unchanged.'}
 (out/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n')
 # Full-rate100ms and compact representative1ms. Preserve maxima/minima in plotting data below.
 np.savez_compressed(out/'boot-window-2msps.npz',t_s=t,I_A=I,V_V=V,P_W=P,range=data['range'])
 with (out/'boot-first-5ms-2msps.csv').open('w') as handle:
  w=csv.writer(handle);w.writerow(['elapsed_us','current_A','voltage_V','power_W','current_range_code']);w.writerows(zip(t[first]*1e6,I[first],V[first],P[first],data['range'][first]))
 print(json.dumps(metrics,indent=2))
