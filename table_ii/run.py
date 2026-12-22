import csv,json,os,resource,subprocess,sys
from pathlib import Path

params=json.loads(Path('selected_configuration.json').read_text())['parameters']
tasks=list(csv.DictReader(open('tasks.csv')))
def cpu():
 u=resource.getrusage(resource.RUSAGE_CHILDREN)
 return u.ru_utime+u.ru_stime

def solve(row):
 k,c=row['instance'],row['config']
 base='data/'+k
 it=int(row['iteration_budget'])
 out=Path('raw')/(row['key']+'.json')
 out.parent.mkdir(exist_ok=True)
 args=[os.getenv('BINARY','./solver'),base+'.txt','--attempts=1','--segment-iters=20','--seed='+row['seed'],
       '--truck-capacity=40','--drone-capacity=2.27',f'--iters={it}',
       '--truck-vmax-file='+base+'.vmax_ij.txt','--truck-theta-file='+base+'.theta_ijl.txt','--result-json='+str(out)]
 args+=['--'+x.replace('_','-')+'='+str(y) for x,y in params.items()]
 before=cpu()
 subprocess.run(args,env=dict(os.environ,PAPER_VARIANT=c),check=True,stdout=subprocess.DEVNULL)
 seconds=cpu()-before
 z=json.loads(out.read_text())
 assert z['feasible'] and z['seed']==int(row['seed']) and z['iteration_budget']==it and z['process_time_limit_seconds']<=0
 assert (z['stop_reason']=='iteration_budget' and z['completed_iterations']==it)
 t,d=z['truck_routes'],z['drone_routes']
 assert len(t)==len(d)==1 and z['parameters']['truck_capacity']==40 and z['parameters']['drone_capacity']==2.27
 assert sorted(x for x in t[0]+d[0] if x)==list(range(1,21))
 lines=Path(base+'.txt').read_text().splitlines()
 assert lines[:2]==['trucks_count 1','drones_count 1']
 assert all(lines[j+5].split()[2]=='1' for j in d[0] if j)
 z.update(instance=k,variant=c,cpu_seconds=seconds,source_commit=os.getenv('GITHUB_SHA'))
 out.write_text(json.dumps(z))
 print(row['key'],z['makespan'],z['stop_reason'],flush=True)

if __name__=='__main__':
 batches=sorted(set(r['batch'] for r in tasks))
 assert len(tasks)==len({r['key'] for r in tasks})==1080 and len(batches)==108
 mode=sys.argv[1]
 if mode=='plan':
  with open(os.environ['GITHUB_OUTPUT'],'a') as f:print('matrix='+json.dumps(batches,separators=(',',':')),file=f)
 elif mode=='collect':
  results=[]
  for r in tasks:
   z=json.loads(Path('raw',r['key']+'.json').read_text())
   assert z['source_commit']==os.getenv('GITHUB_SHA') and z['feasible']
   results.append({**r,**{k:z[k] for k in ['makespan','cpu_seconds','elapsed_seconds','completed_iterations','stop_reason']}})
  with open('observed.csv','w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=results[0]);w.writeheader();w.writerows(results)
  print('Validated',len(results),'solver runs')
 else:
  batch=[r for r in tasks if r['batch']==mode]
  assert len(batch)==10
  failures=[]
  for r in batch:
   try:solve(r)
   except Exception as e:
    print(r['key'],repr(e),flush=True);failures.append(r['key'])
  if failures:sys.exit(str(failures))
