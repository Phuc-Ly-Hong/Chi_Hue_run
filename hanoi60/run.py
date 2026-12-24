"""Ten sequential AMSTS warm starts with held-out, unbuffered replays."""
import csv,hashlib,json,os,resource,subprocess,sys,tempfile,time,zipfile
from array import array
from pathlib import Path
D=Path(__file__).resolve().parent
config=json.loads((D/'cases.json').read_text())

def run(key,solver,archive,out,seconds=60,slots=10):
    t=config['cases'][key]
    assert t['policy']!='PI' or (t['buffer']==0 and not t['tests'])
    out=Path(out).resolve();out.mkdir(exist_ok=True,parents=True)
    command=[str(Path(solver).resolve()),'instance.txt',*config['flags'],'--iters=100000000','--no-improve=100000001',
             f'--time-limit={seconds}','--start-hour=8','--truck-distance-file=truck_distance_m.txt',
             '--drone-distance-file=drone_distance_m.txt']
    with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(archive) as z:
        d=Path(tmp)
        for name in ['instance.txt','truck_distance_m.txt','drone_distance_m.txt']:z.extract(name,d)
        original=(d/'instance.txt').read_text().splitlines()
        eligible={i for i,line in enumerate(original[6:],1) if line.split()[2]=='1'}
        assert len(eligible)==95 and len(original)==106
        start=''.join(kind+' 1: '+' '.join(map(str,t[kind.lower()]))+'\n' for kind in ['Truck','Drone'])
        (d/'start.txt').write_text(start)
        def evaluate(profile,route=None):
            limit=3600 if route else 3600-36*t['buffer']
            lines=[s.rsplit(None,1)[0]+' '+str(limit) for s in original[6:]]
            (d/'instance.txt').write_text('\n'.join(original[:6]+lines)+'\n')
            speed=d/(profile+'.txt')
            if not speed.exists():
                a=array('d');a.frombytes(z.read(profile+'.bin'))
                assert sys.byteorder=='little' and len(a)==122412
                with speed.open('w') as f:
                    for n,v in enumerate(a):
                        h,pos=divmod(n,10201);i,j=divmod(pos,101)
                        f.write(f'{i} {j} {h+6} {v:.17g}\n')
            cmd=command+[f'--seed={seed}',f'--truck-vijl-file={speed.name}']
            if route:cmd.append('--evaluate-solution='+route)
            before=resource.getrusage(resource.RUSAGE_CHILDREN);clock=time.monotonic()
            proc=subprocess.run(cmd,cwd=d,capture_output=True,text=True,timeout=seconds+45)
            elapsed=time.monotonic()-clock;after=resource.getrusage(resource.RUSAGE_CHILDREN)
            if proc.returncode not in ([0,2] if route else [0]):
                raise RuntimeError((key,seed,proc.returncode,proc.stderr[-1500:],proc.stdout[-1200:]))
            audit=json.loads((d/'event_audit.json').read_text())
            with (d/'customer_events.csv').open() as f:events=list(csv.DictReader(f))
            assert all(float(e['limit_sec'])==limit for e in events)
            assert sorted(int(e['customer']) for e in events)==list(range(1,101))
            assert all(int(e['customer']) in eligible for e in events if e['vehicle']=='drone')
            assert audit['capacity_violation']<=1e-10 and audit['energy_violation']<=1e-10
            excess=max(float(e['excess_sec']) for e in events)
            audit.update(excess_s=excess,max_pct=100*excess/limit,feasible=excess<=1e-8,RF=excess>1e-8,
                         limit_s=limit,cpu_s=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,wall_s=elapsed)
            return audit,[(e['vehicle'],e['trip'],e['customer']) for e in events]
        for slot,seed in enumerate(t['seeds'][:slots],1):
            target=out/f'{key}-s{slot:02d}.json'
            if target.exists():raise FileExistsError(target)
            plan,sequence=evaluate(t['profile'])
            initial=float((d/'start_cost.txt').read_text())
            assert abs(initial-t['objective'])<1e-4 and plan['feasible'] and plan['makespan_sec']<=initial+1e-6
            it,elapsed=(d/'search_stats.txt').read_text().split()
            assert int(it)>0 and float(elapsed)>=seconds-1e-6
            solution=(d/'output_solution_best.txt').read_text()
            tests={}
            for day,date in t['tests'].items():
                test,other=evaluate(f"PI-{t['fold']}-{day}",'output_solution_best.txt')
                assert other==sequence
                tests[day]=dict(date=date,**test)
            record=dict(key=key,slot=slot,seed=seed,initial_s=initial,iterations=int(it),search_s=float(elapsed),
                        time_limit_s=seconds,source=t,plan=plan,solution=solution,tests=tests,flags=config['flags'],
                        profiles_sha256=config['profiles_sha256'],archive_sha256=config['archive_sha256'],
                        commit=os.getenv('GITHUB_SHA'),run_id=os.getenv('GITHUB_RUN_ID'),attempt=os.getenv('GITHUB_RUN_ATTEMPT'))
            target.write_text(json.dumps(record))
            print(key,slot,seed,it,elapsed,initial,plan['makespan_sec'],len(tests),flush=True)

if __name__=='__main__':run(*sys.argv[1:])
