#!/usr/bin/env python3
"""Recreate electrical overview and state comparison from this compact package.
Usage: python replot_csv.py [output_directory]
Requires numpy and matplotlib; no original JLS required for these reduced plots.
SPDX-License-Identifier: Apache-2.0
Copyright 2026 Alessandro Pistella
"""
from pathlib import Path
import csv, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
out=Path(sys.argv[1]) if len(sys.argv)>1 else root/'replotted'
out.mkdir(parents=True,exist_ok=True)
with (root/'power-1s.csv').open() as f: power=list(csv.DictReader(f))
with (root/'app-status.csv').open() as f: status=list(csv.DictReader(f))
with (root/'states.csv').open() as f: states=list(csv.DictReader(f))
t=np.array([float(r['recording_s']) for r in power]);mean=np.array([float(r['mean_W']) for r in power]);low=np.array([float(r['min_sample_W']) for r in power]);high=np.array([float(r['max_sample_W']) for r in power])
fig,axes=plt.subplots(2,1,sharex=True,figsize=(12,7))
axes[0].fill_between(t,low,high,alpha=.2,label='sample min/max per 1 s bin');axes[0].plot(t,mean,lw=1,label='1 s mean');axes[0].set_ylabel('DC input / W');axes[0].legend()
axes[1].plot([float(x['t']) for x in status],[float(x['temp']) for x in status]);axes[1].set(xlabel='recording seconds',ylabel='highest thermal zone / °C')
fig.tight_layout();fig.savefig(out/'overview.png',dpi=150);plt.close(fig)
fig,ax=plt.subplots(figsize=(10,5));selected=[s for s in states if s['id'] in ['idle_connected','cpu','llm','combined']];ax.barh([s['id'] for s in selected],[float(s['mean_W']) for s in selected]);ax.set_xlabel('Mean input / W');fig.tight_layout();fig.savefig(out/'profiles.png',dpi=150)
print('Replotted reduced data in',out)
