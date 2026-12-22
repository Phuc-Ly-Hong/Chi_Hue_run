from pathlib import Path
import tempfile,shutil,os,subprocess,json,sys,yaml
p=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as d:
 root=Path(d);kit=root/'kit';kit.mkdir()
 for f in ['inputs','parameters.json','worker.py']:
  (shutil.copytree if f=='inputs' else shutil.copy2)(p/f,kit/f)
 for suffix in ['','200']:
  subprocess.run(['clang++','-O3','-std=c++17',str(p/('src'+suffix)/'v4_table8.cpp'),'-o',str(kit/('solver'+suffix))],check=True)
 os.chdir(root);os.environ['GITHUB_OUTPUT']=str(root/'matrix')
 def call(*args):
  subprocess.run([sys.executable,str(kit/'worker.py'),*args],cwd=(kit if args[0]=='plan' else root),check=True,stdout=subprocess.DEVNULL)
 totals={};limits=0
 for i in range(1,7):
  obj=yaml.load((p.parent/f'.github/workflows/s4-095-batch-{i}.yml').read_text(),Loader=yaml.BaseLoader)
  jobs=obj['jobs'];parallel=int(jobs['timed']['strategy']['max-parallel'])
  assert parallel==int(jobs['calibrate']['strategy']['max-parallel'])
  limits+=parallel
  for scope in ['200','100-200','6-100','all']:
   call('plan',str(i),scope)
   pairs=json.loads(Path('matrix').read_text().splitlines()[-1][6:])
   assert 2+5*len(pairs)<=250
   seen=totals.setdefault(scope,set());assert not seen.intersection(pairs);seen.update(pairs)
 assert limits==40 and {k:len(v) for k,v in totals.items()}=={'200':48,'100-200':96,'6-100':240,'all':288}
 print('all matrices OK',limits,flush=True)
 cases=json.loads((kit/'cases.json').read_text())
 k=next(k for k in cases if k.startswith('6.'))
 (kit/'cases.json').write_text(json.dumps({k:cases[k]}))
 Path('raw').mkdir();Path('baseline').mkdir()
 for seed in (52,53,54):
  pair=f'{k}-{seed}'
  for code in 'ABCDE':
   call('run',pair,code)
   f=Path('out')/(pair+'-'+code+'.json')
   if code=='A':shutil.copy(f,'baseline')
   shutil.move(f,'raw')
 call('collect');print(Path('checks.json').read_text())
