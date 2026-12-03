"""Rebuild this investigation's RESULTS.md and machine-readable summary from saved evidence."""
from pathlib import Path
import csv, json, math, re, statistics, subprocess
import run as r

def gm(xs):return math.exp(statistics.mean(map(math.log,xs)))
def relative(p):return str(Path(p).relative_to(r.HERE))
def load(p):return json.loads(Path(p).read_text())
def accuracy(data):
    vals={a:[v for v in data['validation'] if v['artifact']==a] for a in ['candidate','baseline']}
    key=lambda v:json.dumps([v['case'],v.get('options'),v['shape'],v['causal'],v['seed'],v['scale']],sort_keys=True)
    pairs={key(v):v for v in vals['baseline']}
    worse=sum(v['max_abs_output_error']>pairs[key(v)]['max_abs_output_error']+1e-6 for v in vals['candidate'])
    return {'candidate_cases':len(vals['candidate']),'max_error':{a:max(v['max_abs_output_error'] for v in vs) for a,vs in vals.items()},'worse_cases':worse,'coverage_complete':data['coverage']['complete']}

def profiles():
    out={}
    for p in sorted((r.HERE/'profiles').glob('*/*/raw.csv')):
        rows=list(csv.DictReader(p.open()))[1:]
        def mean(key):return statistics.mean(float(x[key].replace(',','')) for x in rows)
        out.setdefault(p.parent.parent.name,{})[p.parent.name]={
           'excess_theoretical_l2_sectors':mean('memory_l2_theoretical_sectors_global')-mean('memory_l2_theoretical_sectors_global_ideal'),
           'local_theoretical_l2_sectors':mean('memory_l2_theoretical_sectors_local'),
           'registers':mean('launch__registers_per_thread'),
           'profiled_main_time':mean('gpu__time_duration.sum')}
    return out

def table(head,rows):
    # Compact aligned Markdown; values stay short and evidence links use short labels.
    vals=[head,*[[str(v) for v in row] for row in rows]]
    widths=[max(len(row[i]) for row in vals) for i in range(len(head))]
    lines=['| '+' | '.join(v.ljust(w) for v,w in zip(vals[0],widths))+' |',
           '| '+' | '.join('-'*w for w in widths)+' |']
    lines += ['| '+' | '.join(v.ljust(w) for v,w in zip(row,widths))+' |' for row in vals[1:]]
    return lines

def main():
    final=load(r.HERE/'final-confirm.json');selected=load(r.HERE/'selected.json');name=selected['name']
    nv=[load(x['path']) for x in final['vs_nvcc']];old=[load(x['path']) for x in final['vs_tuned']]
    ng=[x['geomean'] for x in final['vs_nvcc']];og=[x['geomean'] for x in final['vs_tuned']]
    fresh=load(r.HERE/'fresh/summary.json');ps=profiles()
    fresh_accuracy=[accuracy(load(p)) for p in sorted((r.HERE/'fresh').glob('*-vs-nvcc-*.json')) if not p.name.endswith('.command.json')]
    allrows=[]
    for batch in ['post','initial','refine','convert','cap']:
        rows=load(r.HERE/f'{batch}-compiles.json');screen=load(r.HERE/f'{batch}-screen.json')
        for row in rows:allrows.append({**row,'screen':screen.get(row['name'],{})})
    complete=[p for p in (r.HERE/'evals').glob('*.json') if isinstance((data:=load(p)),dict) and data.get('status')=='passed']
    summary={'kernel':r.K,'status':'completed','selected':selected,'vs_nvcc':ng,'vs_saved_llvm':og,
       'fresh':fresh,'fresh_accuracy':fresh_accuracy,'accuracy':[accuracy(x) for x in nv],'profiles':ps,
       'compiled_configs':len(allrows),'distinct_cubins_including_control':len({x['sha'] for x in allrows}),
       'passed_evaluations':len(complete),'confirmed_nvcc_win':all(x>1.003 for x in ng) and all(x['geomean']>1.003 for x in fresh['results'])}
    r.save(r.HERE/'SUMMARY.json',summary)
    decision='No repeatable NVCC win established.' if not summary['confirmed_nvcc_win'] else 'The selected configuration consistently beats NVCC in these checks.'
    lines=[f'# FA2 backward FP16 D=256: Nsight-guided pass investigation','',
       'Run status: **completed**. GPU work and long compilation batches ran in `fa2:0.0` on 2026-11-13.','',
       f'**{decision}** The selected store-repair pass gives **{gm(og):.4f}×** versus the saved tuned LLVM build; '
       f'NVCC confirmation scores are **'+', '.join(f'{x:.4f}×' for x in ng)+'**. On the fresh-shape suite it remains **'+f'{gm([x["geomean"] for x in fresh["results"]]):.4f}× NVCC** (about 0.7% slower).','',
       'The original `LLVM19_kernel_results` recommendation, comparison JSON and Excel workbook were not replaced.','',
       '## What was found','',
       '- Nsight Compute reports 98,304 excess theoretical global L2 sectors for the saved LLVM main kernel, versus zero for NVCC, in both sampled shapes.',
       '- SimplifyCFG moved most of a 16-byte dK/dV store to a join block but left its first 2 bytes in the predecessors. The final vectorizer emitted 2+2+4+8-byte stores.',
       '- `fa-merge-tail-stores` moves the remaining store to that join, preserving branch selection through PHIs. ScalarEvolution must prove each pointer-PHI incoming value equivalent. A final load-store vectorizer restores the 128-bit store.',
       '- Reprofiling confirms **zero excess theoretical sectors** after the repair, matching NVCC. This removes a measured inefficiency; it does not by itself guarantee a runtime win over NVCC.',
       '- Spill traffic was already lower in the saved LLVM main kernel than in NVCC in these samples. The remaining gap cannot be explained simply as “LLVM spills more”.','',
       '## Fixed comparison protocol','',
       '- LLVM 19.1.3, the existing CUDA/ptxas toolchain, RTX 3090 `sm_86`; no clock or power settings changed.',
       '- Same FA2 source, FP16 head dimension 256, same dispatch/tile settings and build macros; NVCC uses the existing `-O3 --use_fast_math` reference.',
       '- Timings cover the normal FA2 backward API through the existing evaluator, with CUDA graphs, paired alternating baseline/candidate measurements, 21 rounds and 20 calls per graph.',
       '- Full evaluator validation remains enabled: FP32 reference, same-precision PyTorch tolerance, dq/dk/dv, input protection, output guards, deterministic-backward cases and selected-kernel coverage.',
       '- Profiling is diagnostic. Performance scores come from ordinary unprofiled evaluator runs. Profiler timings and stall-sampling totals are not substituted for benchmark scores.',
       '- The original extended suite was inspected during diagnosis, so it is not claimed as unseen data. Four predeclared additional shapes (8 causal/non-causal benchmarks) were run only after selecting the finalist, at 31 rounds.','',
       '## Final configuration','',
       'Keep the saved flags and append `fa-merge-tail-stores,load-store-vectorizer` to the final function pipeline. No extra scheduler setting, conversion placement or register cap was selected.','',
       '```text','opt (-passes=default<O3>,verify):',*['  '+a for a in selected['flags']['opt']],
       'llc (-O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80):',
       *(['  '+a for a in selected['flags']['llc']] or ['  (no extra flags)']),
       'ptxas (-arch=sm_86 -O3):',*['  '+a for a in selected['flags']['ptxas']],'```','',
       f'The complete pipeline was rebuilt from the original raw IR. Its cubin exactly matches the screened artifact: `{selected["expected_sha"]}`. '
       'Exact flags, plugin/raw hashes and tool commands are saved in [selected.json](selected.json) and `build/final-merge-tail-stores-v2/`.','',
       '## Independent final confirmations','']
    rows=[];refs=[]
    for label,reps in [('New / NVCC',final['vs_nvcc']),('New / saved LLVM',final['vs_tuned'])]:
        for i,x in enumerate(reps,1):
            ref=f'E{len(refs)+1}'
            refs.append(f'[{ref}]: {relative(x["path"])}')
            rows.append([label,i,f'{x["geomean"]:.4f}×',f'{x["worst"]:.4f}×',f'[{ref}]'])
    lines+=table(['Comparison','Run','GeoMean','Worst','Evidence'],rows)
    lines+=['',*refs]
    lines+=['',f'The closing saved-LLVM/NVCC control was **{final["control"]["geomean"]:.4f}×**. '
       f'The identical-cubin self-check was **{load(r.HERE/"summaries/final-self-check.json")["geomean"]:.4f}×**. '
       'Ratios above one are faster; slowdowns are preserved.','',
       '## Best configuration: 20 shape benchmarks','',
       'Medians are averaged over the three final executions. Speedup is the geometric mean of each execution’s median paired speedup; it need not exactly equal the ratio of the displayed rounded times.','']
    shape_rows=[]
    for j,b in enumerate(nv[0]['benchmarks']):
        bs=[rep['benchmarks'][j] for rep in nv]
        shape_rows.append([','.join(map(str,b['shape'][:4])),'Y' if b['causal'] else 'N',
          f'{statistics.mean(x["timings"]["baseline"]["median_us"] for x in bs):.3f}',
          f'{statistics.mean(x["timings"]["candidate"]["median_us"] for x in bs):.3f}',
          f'{gm([x["median_paired_speedup"] for x in bs]):.4f}×'])
    lines+=table(['B,Sq,Sk,H','Causal','NVCC µs','New µs','Speedup'],shape_rows)
    lines+=['','## Fresh shapes: selected before these measurements','']
    lines+=table(['Run','GeoMean / NVCC','Worst'],[[i,f'{x["geomean"]:.4f}×',f'{x["worst"]:.4f}×'] for i,x in enumerate(fresh['results'],1)])
    lines+=['',f'Shapes `(B,Sq,Sk,H)`: '+', '.join('`'+','.join(map(str,s))+'`' for s in fresh['shapes'])+'. Each runs causal and non-causal; D remains 256. Evidence is under `fresh/`.','',
      '## Correctness','']
    for i,data in enumerate(nv,1):
        a=accuracy(data)
        lines.append(f'- Final run {i}: {a["candidate_cases"]} candidate validation cases, selected-kernel coverage complete={a["coverage_complete"]}, '
             f'candidate max error {a["max_error"]["candidate"]:.9g}, NVCC max error {a["max_error"]["baseline"]:.9g}, '
             f'{a["worse_cases"]} cases with greater candidate error (same-case comparison, 1e-6 slack).')
    lines+=['',f'Fresh runs also passed {fresh_accuracy[0]["candidate_cases"]} candidate validation cases each, with complete selected-kernel coverage and '+str(max(x['worse_cases'] for x in fresh_accuracy))+' cases with greater candidate error. No tolerance was relaxed. A `passed` status refers to these tests, not proof for every possible input.','',
       '## Ablations and rejected alternatives','',
       f'{len(allrows)} candidate configurations compiled successfully, yielding {len({x["sha"] for x in allrows})} distinct cubins including the control. '
       'Screening uses six default-shape benchmarks. Duplicate cubins reuse the same code; no invented runtime score is assigned.','']
    screenrows=[]
    for row in allrows:
        s=row['screen'];score=f'{s["geomean"]:.4f}×' if 'geomean' in s else 'same cubin'
        result=s.get('duplicate_of','validated') if 'error' not in s else s['error']
        screenrows.append([row['name'],score,result])
    lines+=table(['Configuration','Vs saved LLVM','Screen result'],screenrows)
    lines+=['','- Guard/if-conversion changes did not beat the store repair alone.',
       '- Moving the exact pure FP16 conversion assembly closer to uses retained 128 allocated preprocessing registers. With the hybrid scheduler it produced the same cubin as the store repair without conversion placement.',
       '- Preprocessing-only caps at 64/80 registers caused substantial spilling and regressed screening. At 80 registers the two selected preprocessing entries use 304/312 spill-store bytes; at 64, 508/528 bytes. These are static ptxas spill statistics, not dynamic bytes per full API call.',
       '- A 96-register preprocessing cap, list-burr, sched4reg, and register-usage-level interactions did not produce a reliable NVCC win. Binary duplicates are recorded explicitly.',
       '- The extra passes remain explicitly invoked experiments. Existing default pipelines were not changed.','',
       '## Compile Time (s)','']
    control=load(r.HERE/'build/control/result.json');new=load(r.HERE/'build/final-merge-tail-stores-v2/result.json')
    lines+=table(['Build','Scope','Compile Time (s)'],[['Saved tuned control','opt + llc + ptxas',f'{control["compile_seconds"]:.3f}'],
          ['Store repair from raw IR','opt + llc + ptxas',f'{new["compile_seconds"]:.3f}']])
    lines+=['','Cheap ablations reused optimized bitcode; their ~1.5-second build records cover llc+ptxas only, not a fresh opt pipeline. '
       'Full builds above are measured wall times and exclude host extension linking. An initial expensive `-verify-each` diagnostic build was stopped; all completed builds use final IR verification.','',
       '## Reproduce / inspect','',
       'From the fa-option-agent directory, use the same Python environment as the tmux job:','',
       '```bash','/data1/miniconda3/bin/python3 pass-plugin/investigations/bwd256-fp16-20261113/summarize.py','```','',
       '- `run.py`: unchanged-project evaluator integration, exact control reproduction, Nsight collection.',
       '- `trials.py`, `post_variants.py`, `refine.py`, `converts.py`, `caps.py`: bounded candidate batches.',
       '- `finalize.py`, `fresh.py`: raw-IR reproduction and independent confirmation.',
       '- `profiles/*/*/main.ncu-rep`, `raw.csv`, `source.csv`: Nsight reports, counters and per-SASS samples.',
       '- `components.csv`: only FA2 kernel timing; `initialization-components.csv` was the initial unfiltered setup capture and is excluded from conclusions.',
       '- `build/*/*.command.json`, `flags.json`, `ptxas.stderr`: exact commands, options, resource/spill logs.',
       '- `FAPasses.before.cpp` and versioned `.cpp`/`.so` snapshots preserve the prior source and each tested plugin.',
       '- Plugin semantic tests: `python -m unittest discover -s pass-plugin/tests -v` (**18 passed**).','',
       'Remaining work: the main-kernel scheduling and the 128-register preprocessing allocation still differ from NVCC. '
       'A consistent improvement there needs a further measured change; this run does not claim that the average parity result solves it.','']
    (r.HERE/'RESULTS.md').write_text('\n'.join(lines))
    print(json.dumps({k:summary[k] for k in ['vs_nvcc','vs_saved_llvm','fresh','confirmed_nvcc_win','passed_evaluations']},indent=2))

if __name__=='__main__':main()
