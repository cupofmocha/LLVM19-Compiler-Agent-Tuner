"""Measure the PHI-aware custom pass and a few scheduler interactions, then independently confirm finalists."""
from concurrent.futures import ThreadPoolExecutor
import copy
import run as r

def main():
    d=r.HERE/'build'/'merge-tail-stores-v2';d.mkdir(parents=True,exist_ok=True)
    r.command([r.BIN/'opt',f'-load-pass-plugin={r.HERE / "libFAPasses-v2.so"}',
               '-passes=function(fa-merge-tail-stores,load-store-vectorizer),verify','--fa-verbose',
               r.HERE/'build/control/opt.bc','-o',d/'late.bc'],d/'post-opt')
    jobs=[('merge-tail-stores-v2',d/'late.bc',None),
          ('merge-tail-stores-v2-hybrid',d/'late.bc','list-hybrid'),
          ('merge-tail-stores-v2-ilp',d/'late.bc','list-ilp'),
          ('no-common-sink-hybrid',r.HERE/'build/no-common-sink/opt.bc','list-hybrid'),
          ('guards-no-common-sink-hybrid',r.HERE/'build/guards-no-common-sink/opt.bc','list-hybrid')]
    def compile_one(job):
        name,bc,sched=job;f=copy.deepcopy(r.FLAGS)
        if sched:f['llc'].append('--pre-RA-sched='+sched)
        return r.compile_variant(name,f,from_bc=bc)
    with ThreadPoolExecutor(3) as pool: results=list(pool.map(compile_one,jobs))
    r.save(r.HERE/'refine-compiles.json',results)
    screen={};seen={r.sha(r.REC):'control'}
    for row in results:
        if 'error' in row:continue
        name=row['name']
        if row['sha'] in seen:screen[name]={'duplicate_of':seen[row['sha']]};continue
        seen[row['sha']]=name
        try:screen[name]=r.evaluate(f'screen-{name}',row['cubin'],r.REC,'default',15)
        except Exception as e:screen[name]={'error':str(e)}
        r.save(r.HERE/'refine-screen.json',screen)
    # Defaults-only screening decides finalists; all extended cases retain the normal validation protocol.
    best=sorted([row for row in results if screen.get(row['name'],{}).get('geomean',0)>1],
                key=lambda row:-screen[row['name']]['geomean'])[:3]
    confirms={}
    for row in best:
        name=row['name'];confirms[name]={}
        for against,base in [('tuned',r.REC),('nvcc',r.NVCC)]:
            confirms[name][against]=[r.evaluate(f'confirm-{name}-vs-{against}-{i}',row['cubin'],base) for i in [1,2]]
        r.save(r.HERE/'refine-confirm.json',confirms)
    r.log('PHI-aware pass and scheduler refinements completed')

if __name__=='__main__':main()
