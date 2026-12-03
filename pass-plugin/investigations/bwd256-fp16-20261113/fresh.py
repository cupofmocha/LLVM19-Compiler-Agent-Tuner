"""Predeclared additional shapes, never used by screening or candidate selection.
Only use after selecting a finalist. Same oracle, guards, CUDA graphs, alternating pairs.
"""
import argparse, json, math, statistics, sys
from pathlib import Path
import run as r
FRESH=[(3,384,640,4),(1,1536,1536,8),(4,96,288,4),(1,2048,512,4)]

def worker(cand,base,cand_so,base_so):
    import evaluate as ev
    ev.shapes=lambda kernel,profile:FRESH
    ev.extra_validation=lambda kernel:[('deterministic backward',FRESH,{'deterministic':True})]
    args=argparse.Namespace(device=0,cand_so=cand_so,base_so=base_so,cand_cubin=cand,
           workloads='extended',quick=False,validate_only=False,rounds=31,launches=20,warmup=5)
    report=ev.worker(args,r.parse(r.K))
    report.update(file=r.K,workload_profile='fresh',rounds=31,launches_per_graph=20,
         shapes=FRESH,artifacts={'candidate':{'path':cand,'sha256':r.sha(cand)},
                               'baseline':{'path':base,'sha256':r.sha(base)}})
    print(json.dumps(report,allow_nan=False))
    return 0 if report['status']=='passed' else 1

def main(cubin):
    cand=Path(cubin);base=r.NVCC
    so1=r.build.extension(r.parse(r.K),cand,'fa_cand')
    so2=r.build.extension(r.parse(r.K),base,'fa_base')
    results=[]
    for i in [1,2]:
        prefix=r.HERE/'fresh'/f'{cand.parent.name}-vs-nvcc-{i}'
        p,_=r.command(['flock',r.ROOT/'LLVM19_kernel_results/gpu.lock',r.PY,__file__,
               '--worker',cand,base,so1,so2],prefix,env=r.build.runtime_env(),cwd=r.AUT)
        data=json.loads(p.stdout.strip().splitlines()[-1]);r.save(prefix.with_suffix('.json'),data)
        ratios=[b['median_paired_speedup'] for b in data['benchmarks']]
        summary={'geomean':math.exp(statistics.mean(map(math.log,ratios))),'worst':min(ratios),
                 'shapes':len(ratios),'status':data['status']}
        results.append(summary);r.log(f'Fresh confirmation {i}: {summary}')
    r.save(r.HERE/'fresh'/'summary.json',{'candidate':str(cand),'shapes':FRESH,'results':results})

if __name__=='__main__':
    if sys.argv[1]=='--worker':sys.exit(worker(*sys.argv[2:]))
    main(sys.argv[1])
