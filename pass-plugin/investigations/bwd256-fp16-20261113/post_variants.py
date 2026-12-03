"""Cheap ablations on the exactly-reproduced tuned IR, using the frozen experimental plugin."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import run as r

def compile_post(name, passes):
    d=r.HERE/'build'/name;d.mkdir(parents=True,exist_ok=True)
    try:
        r.command([r.BIN/'opt',f'-load-pass-plugin={r.HERE / "libFAPasses.so"}',
                   '-passes='+passes+',verify','--fa-verbose',r.HERE/'build/control/opt.bc','-o',d/'late.bc'],d/'post-opt')
        return r.compile_variant(name,from_bc=d/'late.bc')
    except Exception as e:return dict(name=name,error=str(e))

def main():
    r.profile()
    jobs={'merge-tail-stores':'function(fa-merge-tail-stores,load-store-vectorizer)',
          'smem-remat':'function(fa-smem-remat)',
          'late-guards':'function(fa-phi-sink,instcombine,fa-merge-guards,load-store-vectorizer,slp-vectorizer,fa-smem-narrow,fa-nneg-sext)'}
    with ThreadPoolExecutor(3) as pool:results=list(pool.map(lambda kv:compile_post(*kv),jobs.items()))
    r.save(r.HERE/'post-compiles.json',results)
    screen={};seen={r.sha(r.REC):'control'}
    for row in results:
        if 'error' in row: r.log(str(row));continue
        name=row['name']
        if row['sha'] in seen:screen[name]={'duplicate_of':seen[row['sha']]};continue
        seen[row['sha']]=name
        try:screen[name]=r.evaluate(f'screen-{name}',row['cubin'],r.REC,'default',11)
        except Exception as e:screen[name]={'error':str(e)}
        r.save(r.HERE/'post-screen.json',screen)
    r.log('Post-pipeline ablation batch finished')

if __name__=='__main__':main()
