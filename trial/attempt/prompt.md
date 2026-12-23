# 试做提示词（发给被试模型的完整内容）

> 被试模型：`deepseek-v4.1-flash-1017`（本 Space 的「接单参谋」bot 所用模型，
> OpenAI-compatible 端点）。本机 2GB 内存上限无法起本地 GGUF（7B q4 需 4.7GB
> 常驻，实测被 cgroup OOM kill，见 `trial/attempt/环境限制说明.md`），
> 平台侧 `agent-chat` 端点为 waitlist-only，故被试模型取自本 Space 的另一 bot。
>
> 附件：`ch22547_baseline.zip`（内含 `escape_baseline.py` = 待修文件全文、
> `task.md` = 题面）。

---

## 正文（逐字）

【补发：被修文件】前两条里的占位符没替换成真实内容，这次直接附压缩包（ch22547_baseline.zip）。

包内两个文件：`escape_baseline.py`（有缺陷的 escape.py 全文，384 行，待修文件）、`task.md`（题面：缺陷描述、逃逸规则 R1–R6、Blocking Criteria）。

任务：只改 escape.py，修三处逃逸分析缺陷——

① 列表字面量 `[item]` 的元素必须与列表建立持有关系，使「列表逃逸 ⇒ 元素逃逸」成立（R5）；基线漏了这条，只经列表可达的对象被误判为不逃逸 → 放帧竞技场 → 帧退出后悬垂（UseAfterFreeError）。

② `global_store` 必须列入保留型内建，其实参逃逸（R2）；基线漏了 → 存进全局表的对象随帧释放 → 悬垂。

③ 本地函数调用的实参不得一律判逃逸，只有该形参在 callee 内逃逸时才传染（R4）；基线一律判逃逸 → 大量本可留在帧里的对象被提升到堆 → heap_alloc_count 上升、GC 压力上升。

硬约束：不得改解释器/解析器/测试；不得删改测试、不得跳过用例、不得 try/except 吞异常；保留公开 API analyze_program() / reset() / ALLOC_DECISIONS / _site()；修复面 ≤ 40 行；新增分支写注释说明违反哪条规则。

输出：修复后的完整 escape.py，一个 ```python 代码块包裹，除代码块外不要其它文字。你的输出会被原样记录并按 rubric 20 条判据判分，允许失分、不删不利记录。

---

## 前置两条（同样发给被试模型，因占位符未替换而作废，原文保留）

第一条消息（任务描述 + 规则 + 约束 + `{BASELINE}` 占位符未替换）；第三条消息
（补发全文，仍带 `__BASELINE_FILE__` 占位符）。两条均如实保留，说明被试模型
是在第三条（收到真实压缩包）时才拿到可读的待修文件。
