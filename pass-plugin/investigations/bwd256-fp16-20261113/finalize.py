"""Reproduce a selected finalist from raw IR; independent full-suite and fresh-shape confirmation."""
from concurrent.futures import ThreadPoolExecutor
import copy, json, re, sys
import run as r
import fresh

def main(name):
    f=copy.deepcopy(r.FLAGS)
    f['opt'][0]=f'-load-pass-plugin={r.HERE / "libFAPasses-v4.so"}'
    i=next(i for i,a in enumerate(f['opt']) if a.startswith('--fa-optimizer-last='))
    f['opt'][i]=f['opt'][i][:-1]+',fa-merge-tail-stores,load-store-vectorizer)'
    cap=re.search(r'cap(\d+)',name)
    if cap:
        f['opt'][i]+=',fa-preprocess-regcap'
        f['opt'].append('--fa-preprocess-max-registers='+cap.group(1))
    if name.endswith('-hybrid'):f['llc'].append('--pre-RA-sched=list-hybrid')
    elif name.endswith('-list-burr'):f['llc'].append('--pre-RA-sched=list-burr')
    elif name.endswith('-sched4reg'):f['llc'].append('--nvptx-sched4reg')
    if (reg:=re.search(r'regusage(\d+)',name)):f['ptxas'].append('--register-usage-level='+reg.group(1))
    expected=r.HERE/'build'/name/'k.cubin'
    if not expected.exists():raise ValueError(name)
    r.save(r.HERE/'selected.json',{'name':name,'flags':f,'expected_sha':r.sha(expected),
        'plugin_sha':r.sha(r.HERE/'libFAPasses-v4.so'),'raw_sha':r.sha(r.RAW)})
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(r.compile_variant,'final-'+name,f)
        r.profile([('selected-'+name,expected)])
        row=future.result()
    if row.get('sha')!=r.sha(expected):
        r.save(r.HERE/'reproduction-mismatch.json',row)
        raise RuntimeError('Raw-IR reproduction differs; must investigate before using earlier measurements')
    r.log('Final raw-IR pipeline exactly reproduces the selected candidate')
    r.evaluate('final-self-check',expected,expected,'default',21)
    results={}
    results['vs_nvcc']=[r.evaluate(f'final-{name}-vs-nvcc-{i}',expected,r.NVCC) for i in [1,2,3]]
    results['vs_tuned']=[r.evaluate(f'final-{name}-vs-tuned-{i}',expected,r.REC) for i in [1,2]]
    results['control']=r.evaluate('closing-control-vs-nvcc',r.REC,r.NVCC)
    r.save(r.HERE/'final-confirm.json',results)
    fresh.main(str(expected))
    r.log('Final raw-IR reproduction and independent full/fresh shape checks completed')

if __name__=='__main__':main(sys.argv[1])
