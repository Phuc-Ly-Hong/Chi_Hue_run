"""Plan, run and validate the seven Table IV warm-start cases."""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
CASES = {r['instance']: r for r in json.loads((HERE/'starts.json').read_text())}
PARAMS = json.loads((HERE/'parameters.json').read_text())
SEEDS = range(42, 46)
BUDGET = {200: (27000, 7200), 500: (103500, 14400)}
EXPECTED = {
    '200.20.1': ('one_trip', 2.27), '200.20.2': ('multi_trip', 10),
    '200.40.3': ('one_trip', 2.27), '500.20.1': ('one_trip', 10),
    '500.20.3': ('multi_trip', 10), '500.30.2': ('one_trip', 2.27),
    '500.40.1': ('one_trip', 10),
}
assert {k: (r['mode'], r['Qd']) for k,r in CASES.items()} == EXPECTED


def plan():
    for k, case in CASES.items():
        n = int(k.split('.')[0])
        iters, seconds = BUDGET[n]
        assert case['Qt'] == 40 and iters == 9*n*math.ceil(math.sqrt(n))
        for seed in SEEDS:
            yield dict(instance=k, seed=seed, mode=case['mode'], kg=case['Qd'],
                       iterations=iters, seconds=seconds, timeout=seconds//60+15)


def validate(z, case, seed, iterations, seconds):
    n = int(case['instance'].split('.')[0])
    assert z['feasible'] and z['n'] == n and z['seed'] == seed
    assert z['iteration_budget'] == iterations and z['process_time_limit_seconds'] == seconds
    assert z['parameters'] == dict(PARAMS, truck_capacity=40, drone_capacity=case['Qd'])
    assert 0 < z['makespan'] <= case['makespan_s'] + 1e-5
    if z['stop_reason'] == 'iteration_budget':
        assert z['completed_iterations'] == iterations
    else:
        assert z['stop_reason'] == 'process_time_limit' and z['elapsed_seconds'] >= seconds
        assert 0 <= z['completed_iterations'] <= iterations
    t, d = z['truck_routes'], z['drone_routes']
    assert len(t) == len(d) == (5 if n == 200 else 10)
    assert sorted(u for r in t+d for u in r if u) == list(range(1, n+1))
    assert all(r[0] == r[-1] == 0 for r in t+d)
    if case['mode'] == 'one_trip':
        assert all(sum(a != 0 and b == 0 for a,b in zip(r,r[1:])) <= 1 for r in t)


def run(k, seed, solver, out, limits=None):
    case = CASES[k]
    assert seed in SEEDS
    n = int(k.split('.')[0])
    iterations, seconds = limits or BUDGET[n]
    out.mkdir(exist_ok=True, parents=True)
    result = (out/f'{k}-{seed}.json').resolve()
    env = os.environ.copy()
    env.pop('IV_SINGLE', None)
    if case['mode'] == 'one_trip':
        env['IV_SINGLE'] = '1'
    routes = case['truck_routes'] + case['drone_routes']
    stdin = ''.join(' '.join(map(str,[len(r),*r]))+'\n' for r in routes) + str(case['makespan_s'])+'\n'
    cmd = [str(solver.resolve()), k+'.txt', '--attempts=1', f'--seed={seed}',
           '--truck-capacity=40', f"--drone-capacity={case['Qd']}",
           f'--iters={iterations}', f'--no-improve={iterations+1}', f'--segment-iters={n}',
           f'--process-time-limit={seconds}', f'--result-json={result}',
           f'--truck-vmax-file={k}.vmax_ij.txt', f'--truck-theta-file={k}.theta_ijl.txt']
    cmd.extend('--'+key.replace('_','-')+'='+str(value) for key,value in PARAMS.items())
    with tempfile.TemporaryDirectory() as tmp, ZipFile(HERE/'inputs.zip') as archive:
        for suffix in ('.txt', '.vmax_ij.txt', '.theta_ijl.txt'):
            archive.extract(k+suffix, tmp)
        with result.with_suffix('.log').open('w') as log:
            subprocess.run(cmd, cwd=tmp, env=env, input=stdin, text=True, check=True,
                           stdout=log, stderr=subprocess.STDOUT, timeout=seconds+120)
    z = json.loads(result.read_text())
    validate(z,case,seed,iterations,seconds)
    z.update(instance=k, mode=case['mode'], warm_start_s=case['makespan_s'],
             source_row=case['source_row'], warm_start_method=case['method'])
    result.write_text(json.dumps(z,ensure_ascii=False))
    print(k,seed,z['stop_reason'],z['completed_iterations'],z['makespan'],flush=True)


def collect():
    rows = []
    for task in plan():
        k, seed = task['instance'],task['seed']
        z = json.loads(Path(f'raw/{k}-{seed}.json').read_text())
        assert z['instance'] == k and z['mode'] == task['mode']
        validate(z,CASES[k],seed,task['iterations'],task['seconds'])
        rows.append({**task, **{key:z[key] for key in ('warm_start_s','makespan','elapsed_seconds',
                                                       'completed_iterations','stop_reason','feasible')}})
    assert len(rows) == len(list(Path('raw').glob('*.json'))) == 28
    with open('runs.csv','w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    if sys.argv[1] == 'plan':
        print(json.dumps({'include':list(plan())},separators=(',',':')))
    elif sys.argv[1] == 'collect':
        collect()
    elif sys.argv[1] == 'run':
        run(sys.argv[2],int(sys.argv[3]),HERE/'solver',Path('raw'))
    else:
        raise SystemExit('Expected plan, run or collect')
