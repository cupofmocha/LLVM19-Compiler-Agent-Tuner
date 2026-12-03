"""Last bounded batch: preprocessing-only register limits and code-generation interactions."""
from concurrent.futures import ThreadPoolExecutor
import copy
import run as r

def main():
    source=r.HERE/'build/merge-tail-stores-v2/late.bc'
    jobs=[('stores-cap64',64,None,None),('stores-cap80',80,None,None),('stores-cap96',96,None,None),
          ('stores-cap80-hybrid',80,'list-hybrid',None),('stores-regusage0',None,None,0),
          ('stores-regusage10',None,None,10),('stores-list-burr',None,'list-burr',None),
          ('stores-sched4reg',None,'sched4reg',None)]
    def compile_one(job):
        name,cap,sched,regusage=job;d=r.HERE/'build'/name;d.mkdir(parents=True,exist_ok=True)
        bc=source;f=copy.deepcopy(r.FLAGS)
        try:
            if cap:
                bc=d/'late.bc'
                r.command([r.BIN/'opt',f'-load-pass-plugin={r.HERE / "libFAPasses-v4.so"}',
                    '-passes=fa-preprocess-regcap,verify',f'--fa-preprocess-max-registers={cap}',
                    '--fa-verbose',source,'-o',bc],d/'post-opt')
            if sched:f['llc'].append('--nvptx-sched4reg' if sched=='sched4reg' else '--pre-RA-sched='+sched)
            if regusage is not None:f['ptxas'].append(f'--register-usage-level={regusage}')
            return r.compile_variant(name,f,from_bc=bc)
        except Exception as e:return {'name':name,'error':str(e)}
    with ThreadPoolExecutor(3) as pool:results=list(pool.map(compile_one,jobs))
    r.save(r.HERE/'cap-compiles.json',results)
    screen={};seen={r.sha(r.REC):'control',r.sha(r.HERE/'build/merge-tail-stores-v2/k.cubin'):'merge-tail-stores-v2'}
    for row in results:
        if 'error' in row:r.log(str(row));continue
        name=row['name']
        if row['sha'] in seen:screen[name]={'duplicate_of':seen[row['sha']]};continue
        seen[row['sha']]=name
        try:screen[name]=r.evaluate(f'screen-{name}',row['cubin'],r.REC,'default',15)
        except Exception as e:screen[name]={'error':str(e)}
        r.save(r.HERE/'cap-screen.json',screen)
    best=sorted([row for row in results if screen.get(row['name'],{}).get('geomean',0)>1.006],
                key=lambda row:-screen[row['name']]['geomean'])[:3]
    confirms={}
    for row in best:
        name=row['name'];confirms[name]={}
        for against,base in [('tuned',r.REC),('nvcc',r.NVCC)]:
            confirms[name][against]=[r.evaluate(f'confirm-{name}-vs-{against}-{i}',row['cubin'],base) for i in [1,2]]
        r.save(r.HERE/'cap-confirm.json',confirms)
    r.log('Bounded register/scheduling tests completed')

if __name__=='__main__':main()
