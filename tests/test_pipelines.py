import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "pipelines"))
import optagent  # noqa: E402
import tree  # noqa: E402

TEXT = "function<eager-inv>(sroa<modify-cfg>,loop-mssa(licm<allowspeculation>),slp-vectorizer,instcombine),globaldce,verify"


class TreeTest(unittest.TestCase):
    def test_round_trip_and_scopes(self):
        nodes = tree.parse(TEXT)
        self.assertEqual(tree.serialize(nodes), TEXT)
        scopes = {path: scope for path, scope, _ in tree.containers(nodes)}
        self.assertEqual(scopes, {(): "module", (0,): "function", (0, 1): "loop"})
        self.assertEqual(tree.find(nodes, "licm"), [((0, 1), 0)])  # 参数不影响查找

    def test_edits_stay_in_their_container(self):
        nodes = tree.parse(TEXT)
        (path, i), = tree.find(nodes, "slp-vectorizer")
        self.assertEqual(tree.serialize(tree.move(nodes, path, i, 4)),
                         "function<eager-inv>(sroa<modify-cfg>,loop-mssa(licm<allowspeculation>),instcombine,"
                         "slp-vectorizer),globaldce,verify")
        late = tree.insert(tree.delete(nodes, path, i), (), 2, [tree.Node("function", (tree.Node("slp-vectorizer"),))])
        self.assertEqual(tree.serialize(late), "function<eager-inv>(sroa<modify-cfg>,loop-mssa(licm<allowspeculation>),"
                                               "instcombine),globaldce,function(slp-vectorizer),verify")

    def test_expand_real_o3(self):
        with tempfile.TemporaryDirectory() as tmp:
            ll = Path(tmp) / "k.ll"
            ll.write_text('target triple = "nvptx64-nvidia-cuda"\ndefine void @k() {\n  ret void\n}\n')
            nodes = tree.expand(optagent.fa_toolchain.BIN / "opt", ll)
        self.assertEqual(len(tree.find(nodes, "slp-vectorizer")), 1)
        self.assertEqual(tree.parse(tree.serialize(nodes)), nodes)


if __name__ == "__main__":
    unittest.main()
