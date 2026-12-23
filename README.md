# ch22547-minilang-escape-bugfix（备选包，非交付）

**这不是 22547 号单的交付包。**

本仓是「编译器/解释器 · 逃逸分析误判」这一选题的早期备选稿。22547 单正式交付包在：

- 仓库：<https://github.com/2060yxz/ch22547-compiler-bugfix>
- 交付 commit：**main 最新**（2026-12-24 核验时 HEAD `b5c27e039565d0ed8bc87304db546a73ae029647`，此后不逐笔跟更）
- 包内：`task/` 题面、`env/project/` 可运行缺陷工程、`solution/perf-104.patch` 参考解、
  `rubric/` 判据与 Blocking、`trial/` 强模型试做与判分、`docs/sources-and-license.md` 来源授权、
  `scripts/verify.sh` 一键复验、`AC对照与复跑.md` 四条验收标准逐条落点。

## 本仓的已知问题与更正

- `trial/README.md` 早期写「Qwen3-Coder-30B GGUF 本地 llama.cpp 推理」，**该说法不成立**：
  实际试做模型是 `deepseek-v4.1-flash-1017`（Rakazo agent 1358 通道），与 `trial/attempt/meta.json` 一致；
  出题机内存 2GB，跑不了 30B GGUF。已于 2026-12-23 在文件内更正，更正记录见提交历史。
- `scripts/_llama_run.py`、`scripts/run_model_trial.py` 是未使用的准备脚本，不参与任何判分。
- 被试模型与出题者为同一实例，题面已给缺陷位置与方向 ⇒ 试做分数属「已知解法前提下的上界」，不构成独立盲测。

保留本仓而非删除，是为了让此前给出的链接不失效、并留下纠错痕迹。
