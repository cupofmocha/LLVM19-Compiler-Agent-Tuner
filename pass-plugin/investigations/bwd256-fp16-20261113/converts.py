"""Test safe placement of the exact CuTe conversion assembly, alone and with store merging."""
from concurrent.futures import ThreadPoolExecutor
import copy
import run as r

def main():
    jobs=[('sink-converts-dot','control','dot_do_o',False),
          ('stores-sink-converts-dot','merge-tail-stores-v2','dot_do_o',False),
          ('stores-sink-converts-all','merge-tail-stores-v2','',False),
          ('stores-sink-converts-dot-hybrid','merge-tail-stores-v2','dot_do_o',True),
          ('stores-sink-converts-all-hybrid','merge-tail-stores-v2','',True)]
    def compile_one(job):
        name,source,filter_,hybrid=job;d=r.HERE/'build'/name;d.mkdir(parents=True,exist_ok=True)
        bc=r.HERE/'build'/source/('opt.bc' if source=='control' else 'late.bc')
        try:
            r.command([r.BIN/'opt',f'-load-pass-plugin={r.HERE / "libFAPasses-v3.so"}',
                 '-passes=function(fa-sink-half-converts),verify',f'--fa-sink-convert-function={filter_}',
                 '--fa-verbose',bc,'-o',d/'late.bc'],d/'post-opt')
            f=copy.deepcopy(r.FLAGS)
            if hybrid:f['llc'].append('--pre-RA-sched=list-hybrid')
            return r.compile_variant(name,f,from_bc=d/'late.bc')
        except Exception as e:return {'name':name,'error':str(e)}
    with ThreadPoolExecutor(3) as pool:results=list(pool.map(compile_one,jobs))
    r.save(r.HERE/'convert-compiles.json',results)
    screen={};seen={r.sha(r.REC):'control'}
    for row in results:
        if 'error' in row:r.log(str(row));continue
        name=row['name']
        if row['sha'] in seen:screen[name]={'duplicate_of':seen[row['sha']]};continue
        seen[row['sha']]=name
        try:screen[name]=r.evaluate(f'screen-{name}',row['cubin'],r.REC,'default',15)
        except Exception as e:screen[name]={'error':str(e)}
        r.save(r.HERE/'convert-screen.json',screen)
    best=sorted([row for row in results if screen.get(row['name'],{}).get('geomean',0)>1.006],
                key=lambda row:-screen[row['name']]['geomean'])[:3]
    confirms={}
    for row in best:
        name=row['name'];confirms[name]={}
        for against,base in [('tuned',r.REC),('nvcc',r.NVCC)]:
            confirms[name][against]=[r.evaluate(f'confirm-{name}-vs-{against}-{i}',row['cubin'],base) for i in [1,2]]
        r.save(r.HERE/'convert-confirm.json',confirms)
    r.log('Conversion placement tests completed')

if __name__=='__main__':main()
