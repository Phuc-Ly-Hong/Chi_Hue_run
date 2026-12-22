"""S4 stage 1, single-threaded solver, one invocation per matrix job."""
import csv, hashlib, json, math, os, platform, signal, statistics, sys, zipfile
from pathlib import Path
P=Path(__file__).resolve().parent
MAP={'A':'A','B':'C','C':'B','D':'D_paper','E':'E'}
def read(p):return json.loads(Path(p).read_text())
def write(p,x):Path(p).write_text(json.dumps(x,indent=2)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def plan(batch,scope):
 assert scope in ('all','200','100-200','6-100')
 cases=read(P/f'inputs/batch{batch}.json')
 assert len(cases)==16
 keep=[k for k,a in cases.items() if {'all':True,'200':a['n']==200,'100-200':a['n']>=100,'6-100':a['n']<=100}[scope]]
 cases={k:cases[k] for k in keep}
 with zipfile.ZipFile(P/f'inputs/batch{batch}.zip') as z:
  for a in cases.values():
   for file,digest in a['files'].items():
    assert Path(file).name==file
    raw=z.read(file);assert hashlib.sha256(raw).hexdigest()==digest
    Path(file).write_bytes(raw)
 pairs=[k+'-'+str(seed) for k in keep for seed in (52,53,54)]
 assert 0<len(pairs)<=48
 write('cases.json',cases)
 write('info.json',dict(batch=batch,scope=scope,commit=os.environ.get('GITHUB_SHA'),run=os.environ.get('GITHUB_RUN_ID'),
       solver={f:sha(f) for f in ['solver','solver200']},settings=read('parameters.json'),mapping=MAP,clock='CLOCK_PROCESS_CPUTIME_ID'))
 with open(os.environ['GITHUB_OUTPUT'],'a') as f:
  print('pairs='+json.dumps(pairs,separators=(',',':')),file=f)
def run(pair,letter):
 k,seed=pair.split('-');item=read(P/'cases.json')[k];n=item['n']
 assert 52<=int(seed)<=54
 for path,h in item['files'].items():assert sha(P/path)==h
 binary=P/('solver200' if n==200 else 'solver')
 info=read(P/'info.json')
 assert sha(binary)==info['solver'][binary.name]
 params=info['settings']['parameters']|info['settings']['vehicle_parameters']
 args=[str(binary),str(P/(k+'.txt')),'--attempts=1','--seed='+seed,'--scenario='+MAP[letter],'--segment-iters='+str(n),
       '--truck-vmax-file='+str(P/(k+'.vmax_ij.txt')),'--truck-theta-file='+str(P/(k+'.theta_ijl.txt'))]
 args+=['--'+key.replace('_','-')+'='+str(v) for key,v in params.items()]
 if letter=='A':args+=['--iters='+str(9*n*math.ceil(math.sqrt(n)))]
 else:
  a=read('baseline/'+pair+'-A.json')
  assert a['scenario']=='A' and a['seed']==int(seed) and a['n']==n and a['cpu_seconds']>0
  args+=['--process-time-limit='+str(min(7200,a['cpu_seconds']) if n==200 else a['cpu_seconds'])]
 Path('out').mkdir(exist_ok=True)
 args+=['--result-json=out/'+pair+'-'+letter+'.json']
 binary.chmod(0o755)
 if n==200:signal.alarm(7200)
 os.execv(str(binary),args)
def collect():
 cases=read(P/'cases.json');rows=[];means=[];missing=[]
 for k,a in cases.items():
  n=a['n'];scores={c:[] for c in MAP}
  off={j for j,line in enumerate((P/(k+'.txt')).read_text().splitlines()[6:],1) if line.split()[2]=='0'}
  for seed in (52,53,54):
   budget=None
   for c,s in MAP.items():
    path=Path('raw')/f'{k}-{seed}-{c}.json'
    if not path.exists():missing.append(path.name);continue
    z=read(path);stop=z['stop_reason']
    assert (z['n'],z['seed'],z['scenario'])==(n,seed,s)
    assert z['cpu_seconds']>0 and z['parameters']['truck_capacity']==40 and z['parameters']['drone_capacity']==2.27
    if c=='A':
     it=9*n*math.ceil(math.sqrt(n))
     assert z['iteration_budget']==it and ((stop=='iteration_budget' and z['completed_iterations']==it) or (n==200 and stop=='wall_limit'))
     budget=min(7200,z['cpu_seconds']) if n==200 else z['cpu_seconds']
    else:
     assert budget and abs(z['process_time_limit_seconds']-budget)<1e-8 and z['iteration_budget'] is None
     assert (stop=='process_cpu_limit' and z['cpu_seconds']>=budget-1e-8) or (stop=='wall_limit' and n==200)
    assert z['makespan_fleet_neighborhoods']==(list(range(9)) if c=='B' else [7,8])
    assert z.get('workload_fleet_neighborhoods')=={'C':[7,8],'D':list(range(9))}.get(c)
    if z['feasible']:
     t,b=z['truck_routes'],z['drone_routes']
     assert [len(t),len(b)]==a['fleet'] and not off.intersection(sum(b,[]))
     assert sorted(j for r in t+b for j in r if j)==list(range(1,n+1))
     scores[c].append(z['makespan'])
    rows.append([k,n,seed,c,s,budget,z['cpu_seconds'],z['elapsed_seconds'],z['completed_iterations'],stop,z['feasible'],z['makespan']])
  if all(len(v)==3 for v in scores.values()):
   for c,v in scores.items():
    means.append([k,c,min(v),statistics.mean(v),100*(min(v)/min(scores['A'])-1),100*(statistics.mean(v)/statistics.mean(scores['A'])-1)])
 for file,headers,values in [('runs','name n seed paper solver budget_s cpu_s elapsed_s iterations stop feasible makespan_s',rows),('instances','name paper best mean best_gap_pct mean_gap_pct',means)]:
  with open(file+'.csv','w',newline='') as f:
   w=csv.writer(f);w.writerow(headers.split());w.writerows(values)
 write('checks.json',dict(missing=missing,expected=len(cases)*15,found=len(rows),feasible=sum(r[-2] for r in rows),wall_limit=sum(r[-3]=='wall_limit' for r in rows)))
 if missing or len(means)!=len(cases)*5:raise SystemExit('Incomplete results. Review checks.json and raw files.')
if __name__=='__main__':{'plan':plan,'run':run,'collect':collect}[sys.argv[1]](*sys.argv[2:])
