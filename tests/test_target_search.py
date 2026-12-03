"""目标模式的门限、全局预算、进程清理与隔离输出；无需 GPU。"""
import copy
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import optagent
import target_search as target
from agent.deadline import BudgetExpired, run_bounded
from agent.pipeline import StageCache
from agent.spec import Project, sha256_file

sys.path.insert(0, str(ROOT / "autotuner/tuning-agent/tests"))
from test_agent import make_project


def result(score=1.05, worst=1.02):
    return {"geomean": score, "rows": [{"shape": [1,128,128,2,96], "causal": False, "speedup": worst}],
            "coverage": {"complete": True, "missing": []}, "accuracy_regressions": []}


class PolicyTest(unittest.TestCase):
    def test_defaults_and_budget_reserve(self):
        p = target.TargetPolicy()
        self.assertEqual((p.speedup,p.minutes,p.reserve_minutes,p.confirmations), (1.03,300,60,3))
        self.assertEqual(target.TargetPolicy(minutes=20).reserve_minutes,4)
        self.assertEqual((p.local_every,p.local_regression_fraction,p.local_bad_values),(3,.1,2))

    def test_invalid_settings_rejected(self):
        for kwargs in [{"speedup":1}, {"minutes":0}, {"minutes":float('nan')}, {"workers":0},
                       {"reserve_minutes":300}, {"confirmations":2}, {"local_every":1},
                       {"local_bad_values":0}, {"local_regression_fraction":0},
                       {"local_regression_fraction":float('nan')}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                target.TargetPolicy(**kwargs)

    def test_all_three_repeats_must_reach_target(self):
        self.assertTrue(target.verdict([result()]*3,3)["passed"])
        self.assertFalse(target.verdict([result(),result(),result(1.029)],3)["passed"])
        self.assertFalse(target.verdict([result()]*2,3)["passed"])

    def test_accuracy_and_worst_shape_block_target(self):
        self.assertFalse(target.verdict([result(),result(),result(worst=.979)],3)["passed"])
        bad = {**result(),"accuracy_regressions":["lse"]}
        self.assertFalse(target.verdict([result(),bad,result()],3)["passed"])
        bad = {**result(),"coverage":{"complete":False,"missing":["kernel"]}}
        self.assertFalse(target.verdict([bad]*3,3)["passed"])

    def test_plateau_requires_time_and_valid_binary_progress(self):
        p = target.TargetPolicy()
        self.assertFalse(target.stalled(p,39,30,3600))
        self.assertFalse(target.stalled(p,70,29,3600))
        self.assertFalse(target.stalled(p,70,30,3599))
        self.assertTrue(target.stalled(p,70,30,3600))

    def test_per_case_error_anchor_is_stricter_than_aggregate(self):
        row = {"artifact":"candidate", "shape":[1,128,128,2,96], "causal":False, "seed":0,
               "scale":1.,"options":{},"case":"standard calls", "max_abs_output_error":.001,
               "max_abs_lse_error":.00001}
        report={"validation":[row]}; anchor=target.error_map(report)
        self.assertFalse(target.accuracy_regressions(report,anchor))
        bad=copy.deepcopy(report);bad['validation'][0]['max_abs_lse_error']+=.00001
        self.assertTrue(target.accuracy_regressions(bad,anchor))
        self.assertTrue(target.accuracy_regressions({"validation":[]},anchor))

    def test_cli_requires_explicit_opt_in(self):
        proc=subprocess.run([sys.executable,str(ROOT/'optagent.py'),'run','--target-minutes','2'],capture_output=True,text=True)
        self.assertEqual(proc.returncode,2)
        self.assertIn('require --target-nvcc',proc.stderr)

    def test_cli_rejects_destructive_phase_flags_in_target_mode(self):
        proc=subprocess.run([sys.executable,str(ROOT/'optagent.py'),'run','--target-nvcc','--redo','search'],capture_output=True,text=True)
        self.assertEqual(proc.returncode,2)


class DeadlineTest(unittest.TestCase):
    def test_expired_deadline_does_not_launch_process(self):
        with mock.patch('agent.deadline.subprocess.Popen') as launch, self.assertRaises(BudgetExpired):
            run_bounded(['unreachable'],timeout=30,deadline=time.monotonic()-1)
        launch.assert_not_called()

    def test_timeout_cleans_up_evaluator_grandchild(self):
        with tempfile.TemporaryDirectory() as tmp:
            pidfile=Path(tmp)/'pid'
            child="import time; time.sleep(30)"
            parent=("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c',"+repr(child)+"]); "
                    "open("+repr(str(pidfile))+",'w').write(str(p.pid)); time.sleep(30)")
            started=time.monotonic()
            with self.assertRaises(BudgetExpired):
                run_bounded([sys.executable,'-c',parent],timeout=30,deadline=started+.5,capture_output=True,text=True)
            self.assertLess(time.monotonic()-started,2)
            pid=int(pidfile.read_text()); state=Path(f'/proc/{pid}/stat')
            self.assertTrue(not state.exists() or state.read_text().split()[2]=='Z')

    def test_budget_interruption_is_not_cached_as_a_bad_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=make_project(tmp);cache=StageCache(p);src=Path(tmp)/'k1.raw.bc';fp=p.toolchain_fingerprint()
            with self.assertRaises(BudgetExpired):
                cache.build(src,sha256_file(src),{},fp,deadline=time.monotonic()+.08)
            self.assertEqual(list((p.state/'cache').glob('opt/*/*/meta.json')),[])
            self.assertEqual(list((p.state/'cache/tmp').glob('*')),[])
            built=cache.build(src,sha256_file(src),{},fp)
            self.assertTrue(Path(built.artifact).exists())


def fake_run(tmp):
    p=make_project(tmp)
    kernel=Path(tmp)/'results/kernel'; search=kernel/'search'; search.mkdir(parents=True)
    import yaml
    data=yaml.safe_load(p.path.read_text());data['state_dir']=str(p.state)
    (search/'project.yaml').write_text(yaml.safe_dump(data))
    source=Path(tmp)/'k1.raw.bc'; raw_sha=sha256_file(source); blob=p.state/'cas'/raw_sha[:2]/raw_sha
    blob.parent.mkdir(parents=True);blob.write_bytes(source.read_bytes())
    initial={'inlinehint_threshold':5000}
    built=StageCache(p).build(source,raw_sha,initial,p.toolchain_fingerprint())
    rec={'config':initial,'cubin_sha':built.sha,'flags':p.flags_by_stage(initial),
         'toolchain_fp':p.toolchain_fingerprint(),'evidence':{'input_sha':raw_sha,
         'ranked':[{'config':{'inlinehint_threshold':5000,'pragma_unroll_threshold':4096}}]}}
    (search/'recommendation.json').write_text(json.dumps(rec))
    nvcc=Path(tmp)/'nvcc.cubin';nvcc.write_text('NVCC fixture')
    for phase in ['discover','screen','rank']:(kernel/f'{phase}.json').write_text('{}')
    (kernel/'search.json').write_text(json.dumps({'report':str(search/'RECOMMENDATION.md')}))
    (kernel/'nvcc.json').write_text(json.dumps({'nvcc_cubin':str(nvcc),'tuned_cubin':built.artifact}))
    (kernel/'RECOMMENDATION.md').write_text('original recommendation')
    (kernel.parent/'kernel_optimization.xlsx').write_bytes(b'original workbook')
    return SimpleNamespace(dir=kernel,kernel=SimpleNamespace(stem='kernel'),cfg={})


class FakeTarget(target.TargetSearch):
    def measure(self,cubin,label,profile='extended',rounds=31,deadline=None,anchor=True):
        text=Path(cubin).read_text()
        score=1. if 'NVCC fixture' in text else (1.05 if '--pragma-unroll-threshold=4096' in text else .99)
        path=self.folder/'evals'/f'{label}.json'
        row={'artifact':'candidate','case':'fixture','options':{},'shape':[1,128,128,2,96],
             'causal':False,'seed':0,'scale':1.,'max_abs_output_error':.001,'max_abs_lse_error':.00001}
        target.save(path,{'validation':[row]})
        return {**result(score,score),'report':str(path)}


def local_controller(tmp):
    p=make_project(tmp)
    run=SimpleNamespace(dir=Path(tmp)/'results/kernel',kernel=SimpleNamespace(stem='kernel'))
    c=target.TargetSearch(run,target.TargetPolicy(minutes=2))
    c.project=p
    c.center=p.normalize({})
    c.last_gain_score=1.
    return c


def candidate(c, ident, config, score=1., sha=None):
    return {'id':ident,'config':c.project.normalize(config),'status':'passed',
            'geomean':score,'cubin_sha':sha or str(ident),'cubin':str(ident),
            'compile_seconds':2.,'full_compile_seconds':3.,'measurement':result(score,score)}


class LocalPolicyTest(unittest.TestCase):
    def test_local_quota_is_preserved_after_broadening(self):
        for broadened in (False,True):
            with self.subTest(broadened=broadened), tempfile.TemporaryDirectory() as tmp:
                c=local_controller(tmp);c.broadened=broadened
                waiting=[]
                def enqueue(config,user_attrs,**kwargs):waiting.append(user_attrs)
                def ask():
                    attrs=waiting.pop(0) if waiting else {}
                    return SimpleNamespace(user_attrs=attrs,suggest_categorical=lambda k,values:values[0])
                c.study=mock.Mock(enqueue_trial=mock.Mock(side_effect=enqueue),ask=mock.Mock(side_effect=ask))
                with mock.patch.object(c,'take_local',return_value=c.center):
                    for n in range(12):c.suggest(n)
                self.assertEqual(c.record['proposal_origins'],{'local-refine':4,'tpe':8})

    def test_refresh_discards_stale_neighbours_and_skips_known_or_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=local_controller(tmp)
            stale=c.project.normalize({'inline_threshold':500,'max_registers':232})
            c.enqueue(stale)
            center=c.project.normalize({'inlinehint_threshold':5000})
            known={**center,'max_registers':232};pending={**center,'nvptx_sched4reg':True}
            c.configs[c.project.config_key(known)]={}
            c.pending_keys.add(c.project.config_key(pending))
            c.refresh_local(center)
            self.assertNotIn(stale,c.local)
            self.assertNotIn(known,c.local)
            self.assertNotIn(pending,c.local)
            self.assertTrue(c.local)
            self.assertTrue(all(sum(row[k]!=center[k] for k in center)==1 for row in c.local))
            self.assertEqual(c.queued,{c.project.config_key(row) for row in c.local})

    def test_contextual_slowdowns_deprioritize_without_banning(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=local_controller(tmp)
            c.project.knobs['inline_threshold'].values.append(4000)
            c.observe(candidate(c,0,{}))
            c.observe(candidate(c,1,{'inline_threshold':500},.35,sha='bad-one'))
            c.observe(candidate(c,2,{'inline_threshold':2000},.35,sha='bad-one'))
            risky=c.project.normalize({'inline_threshold':4000})
            self.assertIsNone(c.local_risk(risky))  # 同一个 cubin 不算两个独立坏值。
            c.observe(candidate(c,3,{'inline_threshold':2000},.32,sha='bad-two'))
            self.assertEqual(c.local_risk(risky),'inline_threshold')
            self.assertIsNone(c.local_risk({**risky,'max_registers':232}))
            self.assertIsNone(c.local_risk({**c.center,'unroll_threshold':600}))
            safe={**c.center,'unroll_threshold':600}
            c.enqueue(risky);c.enqueue(safe)
            self.assertEqual(c.take_local(),safe)
            self.assertEqual(c.take_local(),risky)  # 延后，但没有删除/禁止。
            self.assertTrue(c.project.representable(risky))
            self.assertEqual(c.record['local_deprioritizations'][0]['knob'],'inline_threshold')
            c.study=mock.Mock()
            c.study.ask.return_value=SimpleNamespace(user_attrs={},suggest_categorical=lambda k,values:risky[k])
            self.assertEqual(c.suggest(1)[1],risky)  # TPE 仍然可以选择这类选项。

    def test_bad_values_in_another_context_do_not_penalize_current_center(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=local_controller(tmp)
            c.observe(candidate(c,1,{'max_registers':232,'inline_threshold':500},.3))
            c.observe(candidate(c,2,{'max_registers':232,'inline_threshold':2000},.2))
            self.assertIsNone(c.local_risk({**c.center,'inline_threshold':500}))

    def test_checkpoint_refreshes_only_after_valid_meaningful_gain(self):
        for outcome,updates in [(result(1.04,1.04),True),(result(.99,.99),False),
                                ({**result(1.05),'accuracy_regressions':['lse']},False),
                                ({**result(1.05),'coverage':{'complete':False,'missing':['kernel']}},False)]:
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as tmp:
                c=local_controller(tmp)
                good=candidate(c,1,{'inlinehint_threshold':5000},1.05)
                c.binaries={'initial':candidate(c,0,{}),'winner':good}
                c.neighbours(c.center);before=list(c.local)
                with mock.patch.object(c,'measure',return_value=outcome):c.checkpoint()
                self.assertEqual(c.record['checkpoints'][-1]['local_center_updated'],updates)
                if updates:
                    self.assertEqual(c.center,good['config'])
                    self.assertTrue(all(sum(row[k]!=c.center[k] for k in c.center)==1 for row in c.local))
                else:
                    self.assertEqual(c.center,c.project.normalize({}))
                    self.assertEqual(list(c.local),before)

    def test_final_summary_retains_best_even_if_last_trial_was_slow(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=local_controller(tmp)
            c.binaries={'good':candidate(c,7,{'inline_threshold':500},.99),
                        'slow':candidate(c,8,{'inline_threshold':2000},.32)}
            summary=c.final_summary()
            self.assertEqual(summary['best_observed']['id'],7)
            text='\n'.join(target.final_summary_lines(summary))
            self.assertIn('0.990000x',text)
            self.assertIn('--inline-threshold=500',text)
            self.assertIn('provisional',text)
            self.assertIn('keep the existing recommendation',text)


class IntegrationTest(unittest.TestCase):
    def test_target_reached_preserves_normal_results_and_reserves_holdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=fake_run(tmp);before=(run.dir/'search.json').read_bytes()
            def startup(device,path,**kwargs):target.save(path,{'idle_confirmed':True})
            controller=FakeTarget(run,target.TargetPolicy(minutes=2,workers=2,batch_size=1))
            console=io.StringIO()
            with mock.patch('target_search.startup_check',side_effect=startup) as guard, contextlib.redirect_stdout(console):
                record=controller.execute()
            self.assertEqual(guard.call_count,1)
            self.assertEqual(record['status'],'completed')
            self.assertEqual(record['stop_reason'],'target_reached')
            self.assertTrue(record['chosen']['reserved_gate']['passed'])
            self.assertTrue(record['historical_files_unchanged'])
            self.assertEqual((run.dir/'search.json').read_bytes(),before)
            self.assertEqual((run.dir.parent/'kernel_optimization.xlsx').read_bytes(),b'original workbook')
            self.assertTrue((controller.folder/'best-validated.cubin').exists())
            self.assertIn('Compile Time (s)',(controller.folder/'RESULTS.md').read_text())
            self.assertTrue((controller.folder/'optuna.sqlite3').exists())
            summary=record['final_summary']
            self.assertTrue(summary['target_reached'])
            self.assertTrue(summary['selected']['validation_passed'])
            self.assertEqual(summary['best_observed']['config']['pragma_unroll_threshold'],4096)
            for line in target.final_summary_lines(summary):
                self.assertIn(line,console.getvalue())
                self.assertIn(line,(controller.folder/'agent.log').read_text())
                self.assertIn(line,(controller.folder/'RESULTS.md').read_text())
            self.assertIn('--pragma-unroll-threshold=4096',console.getvalue())
            saved=json.loads((controller.folder/'SUMMARY.json').read_text())
            self.assertEqual(saved['final_summary'],summary)

    def test_time_budget_exit_keeps_partial_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            controller=FakeTarget(fake_run(tmp),target.TargetPolicy(minutes=2))
            with mock.patch.object(controller,'prepare',side_effect=BudgetExpired('test')):
                record=controller.execute()
            self.assertEqual(record['stop_reason'],'budget_exhausted')
            self.assertTrue(record['confirmation_incomplete'])
            self.assertTrue((controller.folder/'RESULTS.md').exists())
            self.assertIsNone(record['final_summary']['best_observed'])
            self.assertIn('Best observed trial: unavailable',(controller.folder/'agent.log').read_text())

    def test_budget_after_preparation_reports_incumbent_and_its_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=FakeTarget(fake_run(tmp),target.TargetPolicy(minutes=2))
            with mock.patch('target_search.startup_check'), mock.patch.object(c,'search',side_effect=BudgetExpired('test')):
                record=c.execute()
            self.assertEqual(record['final_summary']['best_observed']['id'],'incumbent')
            self.assertIsNone(record['final_summary']['selected'])
            log=(c.folder/'agent.log').read_text()
            self.assertIn('0.990000x',log)
            self.assertIn('--inlinehint-threshold=5000',log)
            self.assertIn('No fully validated final selection',log)

    def test_interrupt_and_runtime_failure_still_log_best_config(self):
        for failure in (KeyboardInterrupt(),RuntimeError('fixture')):
            with self.subTest(failure=type(failure)),tempfile.TemporaryDirectory() as tmp:
                c=FakeTarget(fake_run(tmp),target.TargetPolicy(minutes=2))
                with mock.patch('target_search.startup_check'),mock.patch.object(c,'search',side_effect=failure):
                    with self.assertRaises(type(failure)):c.execute()
                saved=json.loads((c.folder/'SUMMARY.json').read_text())
                self.assertEqual(saved['final_summary']['best_observed']['id'],'incumbent')
                log=(c.folder/'agent.log').read_text()
                self.assertIn('Best observed trial: incumbent',log)
                self.assertIn('--inlinehint-threshold=5000',log)
                self.assertIn('keep the existing recommendation',log)

    def test_reserved_accuracy_failure_is_not_presented_as_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=FakeTarget(fake_run(tmp),target.TargetPolicy(minutes=2,workers=2,batch_size=1))
            measure=c.measure
            def bad_reserved(cubin,label,**kwargs):
                out=measure(cubin,label,**kwargs)
                if label.startswith('reserved-final-'):out['accuracy_regressions']=['fixture lse']
                return out
            with mock.patch('target_search.startup_check'),mock.patch.object(c,'measure',side_effect=bad_reserved):
                record=c.execute()
            self.assertEqual(record['stop_reason'],'validation_failed')
            self.assertFalse(record['final_summary']['selected']['validation_passed'])
            self.assertFalse((c.folder/'best-validated.cubin').exists())
            self.assertIn('keep the existing recommendation',(c.folder/'agent.log').read_text())

    def test_missing_prerequisites_do_not_rebuild_normal_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=SimpleNamespace(dir=Path(tmp),cfg={})
            folder=Path(tmp)/'target';folder.mkdir()
            with self.assertRaisesRegex(ValueError,'tested kernel'):
                target.create_project(run,folder,target.TargetPolicy())

    def test_optional_workload_file_does_not_change_defaults(self):
        original=optagent.fa_kernels.WORKLOAD_FILE
        k=optagent.fa_kernels.parse('flash_fwd_hdim96_bf16_sm80')
        before=optagent.fa_kernels.shapes(k,'extended')
        with tempfile.TemporaryDirectory() as tmp:
            custom=Path(tmp)/'shapes.json';custom.write_text(json.dumps({'heldout':[[1,96,96,2]]}))
            try:
                optagent.fa_kernels.WORKLOAD_FILE=custom
                self.assertEqual(optagent.fa_kernels.shapes(k,'heldout'),[[1,96,96,2]])
            finally:
                optagent.fa_kernels.WORKLOAD_FILE=original
        self.assertEqual(optagent.fa_kernels.shapes(k,'extended'),before)


if __name__=='__main__':
    unittest.main()
