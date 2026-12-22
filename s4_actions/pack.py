"""Freeze the local S4 schedule and 96 input triples into balanced groups."""
from pathlib import Path
import csv,hashlib,json,zipfile
P=Path(__file__).resolve().parent
root=P.parent
with (root/'result_0.95/S4/audit/proposed_schedule.csv').open() as f:
 rows=[a for a in csv.DictReader(f) if a['stage']=='1']
assert len(rows)==1440
names={r['name']:r for r in rows}
assert len(names)==96
order=sorted(names,key=lambda k:tuple(map(int,k.split('.'))),reverse=True)
for i in range(6):
 keys=order[i::6]
 case={}
 with zipfile.ZipFile(P/f'inputs/batch{i+1}.zip','w') as z:
  for k in keys:
   r=names[k];p=root/'data_0.95'/r['input_path']
   fleet=[int(l.split()[1]) for l in p.read_text().splitlines()[:2]]
   assert fleet==[int(r['trucks']),int(r['drones'])]
   if int(r['n'])==20:assert fleet==[1,1]
   case[k]=dict(n=int(r['n']),fleet=fleet,files={})
   for suffix in ('.txt','.vmax_ij.txt','.theta_ijl.txt'):
    b=p.with_suffix(suffix).read_bytes()
    case[k]['files'][k+suffix]=hashlib.sha256(b).hexdigest()
    z.writestr(zipfile.ZipInfo(k+suffix),b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
 (P/f'inputs/batch{i+1}.json').write_text(json.dumps(case,indent=2)+'\n')
 print(i+1,len(keys),[k for k in keys if k.startswith('200.')])
