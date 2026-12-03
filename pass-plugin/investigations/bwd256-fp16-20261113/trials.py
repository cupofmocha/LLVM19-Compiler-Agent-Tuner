"""Small, profiling-directed ablations; control flags/artifacts are immutable."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy, json, sys
from pathlib import Path
import run as r

def flags(prefix='', nosink=False, hybrid=False):
    f=copy.deepcopy(r.FLAGS)
    i=next(i for i,a in enumerate(f['opt']) if a.startswith('--fa-optimizer-last='))
    if prefix:f['opt'][i]=f['opt'][i].replace('function(',f'function({prefix},',1)
    if nosink:f['opt'].append('--simplifycfg-sink-common=false')
    if hybrid:f['llc'].append('--pre-RA-sched=list-hybrid')
    return f

def main():
    jobs={
      'guards':flags('fa-phi-sink,instcombine,fa-merge-guards'),
      'ifcvt-guards':flags('fa-if-convert,fa-phi-sink,instcombine,fa-merge-guards'),
      'no-common-sink':flags(nosink=True),
      'guards-no-common-sink':flags('fa-phi-sink,instcombine,fa-merge-guards',nosink=True),
    }
    results=[]
    with ThreadPoolExecutor(4) as pool:
        futs=[pool.submit(r.compile_variant,n,f) for n,f in jobs.items()]
        for fut in as_completed(futs):
            results.append(fut.result())
            r.save(r.HERE/'initial-compiles.json',results)
    # Keep the original recommendation as a stable reference; only default search shapes are used here.
    seen={r.sha(r.REC):'control'}
    screen={}
    for row in results:
        if 'error' in row: continue
        name=row['name']
        if row['sha'] in seen:
            screen[name]={'duplicate_of':seen[row['sha']]};continue
        seen[row['sha']]=name
        try:screen[name]=r.evaluate(f'screen-{name}',row['cubin'],r.REC,'default',11)
        except Exception as e:screen[name]={'error':str(e)}
        r.save(r.HERE/'initial-screen.json',screen)
    best=sorted([row for row in results if screen.get(row['name'],{}).get('geomean',0)>1],
                key=lambda row:-screen[row['name']]['geomean'])[:2]
    confirms={}
    for row in best:
        name=row['name'];confirms[name]={}
        for against,base in [('tuned',r.REC),('nvcc',r.NVCC)]:
            confirms[name][against]=[r.evaluate(f'confirm-{name}-vs-{against}-{i}',row['cubin'],base) for i in [1,2]]
        r.save(r.HERE/'initial-confirm.json',confirms)
    r.log('Initial ablation batch finished')

if __name__=='__main__':main()
