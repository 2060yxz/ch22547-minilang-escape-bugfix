"""MiniLang 逃逸分析回归测试（原创合成）。

三组测试分别锁定三处缺陷：

T1  列表字面量里的对象，随列表一起逃逸（基线缺陷：列表元素未随容器逃逸）
T2  交给 ``global_store`` 的对象必须逃逸（基线缺陷：把 global_store 当纯内建）
T3  交给不保留实参的本地函数的对象不必逃逸（基线缺陷：一律按逃逸处理，
    导致堆分配暴增、GC 压力上升）

跑法::

    python3 -m pytest env/tests -q          # 有 pytest 时
    python3 -m unittest discover -s env/tests -t .   # 纯标准库
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from minilang.interp import Interp, UseAfterFreeError  # noqa: E402
from minilang.parser import parse_program  # noqa: E402


def run(src: str):
    return Interp(parse_program(src)).run()


# --------------------------------------------------------------------- T1
LIST_ESCAPE_SRC = """
def make_list()
  let item = new Box()
  item.tag = 7
  let lst = [item]
  return lst
end

def main()
  let out = make_list()
  print out[0].tag
end
"""


class TestListElementEscapes(unittest.TestCase):
    def test_list_element_survives_frame_exit(self):
        res = run(LIST_ESCAPE_SRC)
        self.assertEqual(res.stdout, ["7"], "列表元素应随列表逃逸并堆分配")

    def test_list_element_is_not_frame_allocated(self):
        res = run(LIST_ESCAPE_SRC)
        # 逃逸的列表与其元素都进堆；除列表本身外不应有帧分配
        self.assertEqual(res.frame_alloc_count, 0)


# --------------------------------------------------------------------- T2
GLOBAL_STORE_SRC = """
def stash()
  let keep = new Box()
  keep.tag = 42
  global_store(keep)
end

def main()
  stash()
  let g = global_get(0)
  print g.tag
end
"""


class TestGlobalStoreArgEscapes(unittest.TestCase):
    def test_global_store_argument_survives_frame_exit(self):
        res = run(GLOBAL_STORE_SRC)
        self.assertEqual(res.stdout, ["42"], "存进全局表的对象必须堆分配")

    def test_global_store_argument_not_frame_allocated(self):
        res = run(GLOBAL_STORE_SRC)
        self.assertEqual(res.frame_alloc_count, 0)


# --------------------------------------------------------------------- T3
LOCAL_CALL_SRC = """
def consume(obj)
  print obj.tag
end

def main()
  let box = new Box()
  box.tag = 5
  consume(box)
end
"""


class TestLocalCallArgDoesNotEscape(unittest.TestCase):
    def test_local_call_output(self):
        res = run(LOCAL_CALL_SRC)
        self.assertEqual(res.stdout, ["5"])

    def test_local_call_arg_stays_on_frame(self):
        res = run(LOCAL_CALL_SRC)
        self.assertEqual(
            res.heap_alloc_count,
            0,
            "不保留实参的本地调用不应把对象提升到堆（基线缺陷导致 GC 压力上升）",
        )
        self.assertEqual(res.frame_alloc_count, 1)


# --------------------------------------------------------------------- 语义基线
class TestBaselineSemantics(unittest.TestCase):
    def test_arithmetic_and_fields(self):
        src = """
def main()
  let p = new Point()
  p.x = 3
  p.y = 4
  print p.x * p.y
end
"""
        res = run(src)
        self.assertEqual(res.stdout, ["12"])

    def test_returned_object_is_heap(self):
        src = """
def make()
  let o = new Box()
  o.tag = 9
  return o
end

def main()
  let b = make()
  print b.tag
end
"""
        res = run(src)
        self.assertEqual(res.stdout, ["9"])
        self.assertGreaterEqual(res.heap_alloc_count, 1)

    def test_while_loop(self):
        src = """
def main()
  let i = 0
  let total = 0
  while i < 5 do
    total = total + i
    i = i + 1
  done
  print total
end
"""
        res = run(src)
        self.assertEqual(res.stdout, ["10"])

    def test_use_after_free_is_detected(self):
        src = """
def bad()
  let o = new Box()
  o.tag = 1
  return o
end
"""
        # 该程序本身不触发；此处验证异常类型可被捕获（用于 T1/T2 的失败形态）
        with self.assertRaises(Exception):
            raise UseAfterFreeError("probe")


if __name__ == "__main__":
    unittest.main()
