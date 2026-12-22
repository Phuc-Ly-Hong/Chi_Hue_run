from pathlib import Path
p=Path(__file__).resolve().parent
for i,limit in enumerate([7,7,7,7,6,6],1):
 (p.parent/f'.github/workflows/s4-095-batch-{i}.yml').write_text((p/'workflow.template').read_text().replace('@B@',str(i)).replace('@L@',str(limit)))
