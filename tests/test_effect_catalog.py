"""Effect 目录补齐必须保留手工内容、计数准确，且反复生成不重复添加。"""
import sys
import unittest
from pathlib import Path
from openpyxl import Workbook
from openpyxl.comments import Comment

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from effect_catalog import DESCRIPTIONS, LATEST, SHEET, sync_effect_catalog


class EffectCatalogTest(unittest.TestCase):
    def fixture(self):
        wb = Workbook();ws = wb.active;ws.title = SHEET
        ws['A2'] = '手工历史：不可更改';ws['D20'] = 0.987
        ws['I1'] = 'Custom pass';ws['J1'] = '作用'
        ws['I2'] = 'fa-param-global';ws['J2'] = '用户写的说明'
        ws['J2'].comment = Comment('用户批注', 'user')
        ws['I3'] = '流水线选择';ws['J3'] = '自定义 pass';ws['K3'] = '数量';ws['L3'] = 'LLVM pass'
        ws['I4'] = 'base';ws['J4'] = '用户写的流水线说明';ws['K4'] = 1
        ws['I5'] = '注：用户保留的备注'
        choices = {'base': {'args': ['--fa-optimizer-last=function(fa-param-global,load-store-vectorizer)']},
                   'base+stores': {'args': ['--fa-skip=slp-vectorizer', '--fa-optimizer-last=function(fa-param-global,fa-merge-tail-stores,load-store-vectorizer)']}}
        return wb, ws, choices

    def test_adds_catalog_without_overwriting_manual_content(self):
        wb, ws, choices = self.fixture()
        sync_effect_catalog(wb, choices)
        self.assertEqual(ws['A2'].value, '手工历史：不可更改')
        self.assertEqual(ws['D20'].value, 0.987)
        self.assertEqual(ws['J2'].value, '用户写的说明')
        self.assertEqual(ws['J2'].comment.text, '用户批注')
        values = {ws.cell(i, 9).value: i for i in range(1, ws.max_row+1)}
        self.assertTrue(set(DESCRIPTIONS).issubset(values))
        self.assertIn('注：用户保留的备注', values)
        self.assertEqual(ws.cell(values['base'], 10).value, '用户写的流水线说明')
        row = values['base+stores']
        self.assertEqual(ws.cell(row, 11).value, 2)
        self.assertIn('load-store-vectorizer', ws.cell(row, 12).value)
        self.assertTrue(ws.cell(row, 10).alignment.wrap_text)
        snapshot = [(c.coordinate, c.value, c.style_id) for r in ws for c in r]
        sync_effect_catalog(wb, choices)
        self.assertEqual(snapshot, [(c.coordinate, c.value, c.style_id) for r in ws for c in r])

    def test_latest_note_updates_without_duplicates(self):
        wb, ws, choices = self.fixture()
        result = {'pipeline':'base+stores\nfull flags', 'speedup':3.19920783, 'tuned_vs_nvcc':1.001725,
                  'tuned_vs_nvcc_unseen':0.999688, 'flags':'opt: --inline-threshold=3600'}
        sync_effect_catalog(wb, choices, result)
        result['tuned_vs_nvcc'] = 1.0025
        sync_effect_catalog(wb, choices, result)
        notes = [row for row in range(1, ws.max_row+1) if ws.cell(row, 9).value == LATEST]
        self.assertEqual(len(notes), 1)
        text = ws.cell(notes[0], 10).value
        self.assertIn('1.0025×', text)
        self.assertIn('不能全部归因于单个 pass', text)

    def test_does_not_guess_a_missing_or_changed_layout(self):
        wb = Workbook();sync_effect_catalog(wb, {})
        self.assertEqual(wb.sheetnames, ['Sheet'])
        wb.active.title = SHEET;wb.active['I1']='用户的新布局'
        sync_effect_catalog(wb, {})
        self.assertEqual(wb.active.max_row, 1)
        self.assertEqual(wb.active['I1'].value, '用户的新布局')


if __name__ == '__main__':unittest.main()
