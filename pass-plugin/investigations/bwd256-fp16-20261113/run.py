"""Isolated, reproducible Nsight investigation; never overwrites the saved recommendation.
Run this script in fa2:0.0. Candidate evaluation uses the project's unchanged full validator.
"""
from pathlib import Path
import concurrent.futures, copy, csv, fcntl, hashlib, io, json, math, os, statistics, subprocess, sys, time
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUT = ROOT / 'autotuner'
BIN = ROOT / 'toolchain/llvm-19.1.3/bin'
PY = '/data1/miniconda3/bin/python3'
K = 'flash_bwd_hdim256_fp16_sm80'
sys.path.insert(0, str(AUT))
import build
from kernels import parse
SAVED = ROOT / 'LLVM19_kernel_results' / K
FLAGS = json.loads((SAVED / 'search.json').read_text())['flags']
REC = Path(json.loads((SAVED / 'search.json').read_text())['report']).with_name('recommended.cubin')
NVCC = Path(json.loads((SAVED / 'nvcc.json').read_text())['nvcc_cubin'])
RAW = next((ROOT / 'autotuner/build/llvm-19.1.3' / K).glob('*-3a2d17c1.raw.bc'))

def log(s):
    print(f'[{time.strftime("%H:%M:%S")}] {s}', flush=True)

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + '\n')

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def command(cmd, prefix, timeout=1500, env=None, cwd=ROOT):
    prefix.parent.mkdir(parents=True, exist_ok=True)
    save(prefix.with_suffix('.command.json'), list(map(str, cmd)))
    start = time.monotonic()
    p = subprocess.run(list(map(str,cmd)), capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    prefix.with_suffix('.stdout').write_text(p.stdout)
    prefix.with_suffix('.stderr').write_text(p.stderr)
    if p.returncode:
        raise RuntimeError(f'{cmd[0]} failed ({p.returncode}): {p.stderr[-1800:]} {p.stdout[-1000:]}')
    return p, time.monotonic()-start

def evaluate(label, cand, base, profile='extended', rounds=21):
    out = HERE / 'evals' / f'{label}.json'
    if not out.exists():
        command(['flock', ROOT/'LLVM19_kernel_results/gpu.lock', PY, AUT/'evaluate.py', '--file', K,
                 '--cubin',cand,'--baseline',base,'--workloads',profile,'--rounds',str(rounds),
                 '--output',out], out.with_suffix(''), timeout=1500)
    r=json.loads(out.read_text())
    if r.get('status') != 'passed':
        raise RuntimeError(f'{label}: validation failed {r.get("error")}')
    if not r.get('coverage',{}).get('complete'):
        raise RuntimeError(f'{label}: incomplete selected-kernel coverage')
    ratios=[b['median_paired_speedup'] for b in r['benchmarks']]
    result=dict(geomean=math.exp(statistics.mean(map(math.log,ratios))), worst=min(ratios), shapes=len(ratios),
                validation_records=len(r['validation']), candidate_cases=sum(v['artifact']=='candidate' for v in r['validation']), stable=r['timing_stability_check_passed'],path=str(out))
    log(f'{label}: {result}')
    save(HERE/'summaries'/f'{label}.json',result)
    return result

def compile_variant(name, flags=None, passes=None, from_bc=None):
    d=HERE/'build'/name
    d.mkdir(parents=True,exist_ok=True)
    f=copy.deepcopy(flags or FLAGS)
    if passes:
        i=next(i for i,a in enumerate(f['opt']) if a.startswith('--fa-optimizer-last='))
        f['opt'][i]=f['opt'][i][:-1]+','+passes+')'
    save(d/'flags.json',f)
    cubin=d/'k.cubin'
    if cubin.exists():
        return dict(name=name,cubin=str(cubin),sha=sha(cubin))
    start=time.monotonic()
    try:
        if not from_bc:
            command([BIN/'opt','-passes=default<O3>,verify',RAW,'-o',d/'opt.bc',*f['opt'],'--fa-verbose'], d/'opt')
        command([BIN/'llc','-O3','-march=nvptx64','-mcpu=sm_86','-mattr=+ptx80',from_bc or d/'opt.bc','-o',d/'k.ptx',*f['llc']],d/'llc')
        command(['/usr/bin/ptxas','-arch=sm_86','-O3','-v',d/'k.ptx','-o',cubin,*f['ptxas']],d/'ptxas')
        result=dict(name=name,cubin=str(cubin),sha=sha(cubin),compile_seconds=time.monotonic()-start)
    except Exception as e:
        result=dict(name=name,error=str(e),compile_seconds=time.monotonic()-start)
    save(d/'result.json',result)
    log(f'compile {name}: {result}')
    return result

def worker(shape,causal,so,calls):
    import torch as t
    import evaluate as ev
    t.cuda.set_device(0)
    t.backends.cuda.matmul.allow_tf32=False
    ext=ev.load(so,'fa_cand')
    case=ev.Case(t,parse(K),tuple(map(int,shape.split(','))),causal=='1',123,1.)
    out=case.outputs()[0]
    case.verify(case.call(ext,out))
    for _ in range(int(calls)): case.call(ext,out)
    t.cuda.synchronize()

def profile(builds=None):
    for shape, causal in [('1,128,1024,8','1'),('2,512,512,8','0')]:
        for label,cubin in (builds or [('nvcc',NVCC),('tuned',REC)]):
            d=HERE/'profiles'/f'{shape.replace(",","x")}-c{causal}'/label
            d.mkdir(parents=True,exist_ok=True)
            so=build.extension(parse(K),cubin,'fa_cand')
            work=[PY,__file__,'worker',shape,causal,str(so),'24']
            if not (d/'main.ncu-rep').exists():
                log(f'Nsight main: {shape} causal={causal} {label}')
                with open(ROOT/'LLVM19_kernel_results/gpu.lock','a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    command(['ncu','--cache-control','none','--clock-control','none','--kernel-name','regex:flash_bwd_dq_dk_dv',
                      '--launch-skip','4','--launch-count','3','--section','LaunchStats','--section','Occupancy',
                      '--section','SpeedOfLight','--section','MemoryWorkloadAnalysis','--section','WarpStateStats',
                      '--section','SourceCounters','--sampling-interval','0','--import-source','no','-f','-o',d/'main',*work],
                      d/'collect',env=build.runtime_env(),cwd=AUT)
                for page,extra in [('raw',[]),('source',['--print-source','sass'])]:
                    p,_=command(['ncu','--import',d/'main.ncu-rep','--page',page,'--csv',*extra],d/f'export-{page}')
                    (d/f'{page}.csv').write_text(p.stdout)
            if not (d/'components.csv').exists():
                log(f'Nsight component timings: {shape} causal={causal} {label}')
                with open(ROOT/'LLVM19_kernel_results/gpu.lock','a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    p,_=command(['ncu','--cache-control','none','--clock-control','none','--metrics',
                       'gpu__time_duration.sum,sm__cycles_elapsed.max,smsp__inst_executed.sum','--kernel-name','regex:flash_bwd_','--launch-skip','12',
                       '--launch-count','32','--csv',*work],d/'components',env=build.runtime_env(),cwd=AUT)
                (d/'components.csv').write_text(p.stdout)
    log('Nsight profiling completed')

def diagnose():
    log(f'Start {K}; saved cubin {sha(REC)}')
    save(HERE/'controls.json', dict(kernel=K,flags=FLAGS,raw=str(RAW),tuned=str(REC),nvcc=str(NVCC),
        tuned_sha=sha(REC),nvcc_sha=sha(NVCC),llvm='19.1.3',date=time.strftime('%Y-%m-%d %H:%M:%S')))
    for i in [1,2]: evaluate(f'control-vs-nvcc-{i}',REC,NVCC)
    # CPU compilation and GPU profiling are independent; GPU work still holds the project lock.
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        future=pool.submit(compile_variant,'control')
        command(['/usr/bin/cuobjdump','--dump-sass',NVCC],HERE/'nvcc-sass')
        command(['/usr/bin/cuobjdump','--dump-sass',REC],HERE/'tuned-sass')
        profile()
        r=future.result()
    if r.get('sha') != sha(REC): raise RuntimeError(f'Control rebuild mismatch: {r}')
    log('Control build exactly reproduces the saved recommended cubin')

if __name__=='__main__':
    if sys.argv[1]=='worker':worker(*sys.argv[2:])
    elif sys.argv[1]=='diagnose':diagnose()
    elif sys.argv[1]=='profile':profile()
