"""Recalculate profile summaries from the compact recorded-interval CSV.
Run: python reproduce.py (standard library only).
Original 10 kHz JLS integration is identified by source hash in the manifest.
"""
from pathlib import Path
import csv,json,math
root=Path(__file__).resolve().parent
rows=list(csv.DictReader((root/'throughput-bins.csv').open()))
reference=json.loads((root/'efficiency-summary.json').read_text())
for profile in reference['profiles']:
 selected=[r for r in rows if r['run']==profile['run'] and r['phase']==profile['phase'] and (profile['selection']=='complete-status-intervals' or float(r['stream_rate_per_s'])>=8)]
 energy=sum(float(r['energy_J']) for r in selected)
 output=sum(float(r['estimated_output_units']) for r in selected)
 duration=sum(float(r['duration_s']) for r in selected)
 incremental=sum(float(r['incremental_energy_J']) for r in selected)
 for observed,expected in [(energy,profile['energy_J']),(output,profile['estimated_output_units']),(duration,profile['seconds']),(energy/output,profile['gross_J_per_output_unit']),(incremental/output,profile['incremental_J_per_output_unit'])]:
  assert math.isclose(observed,expected,rel_tol=1e-11,abs_tol=1e-8),(observed,expected)
 print(profile['run'],profile['phase'],profile['selection'],f'{output/duration:.3f} units/s',f'{energy/output:.3f} J/unit')
print('PASS: all eight interval selections reproduce the published calculation record.')
