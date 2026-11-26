# 评价与交接材料

`development_v1/` 包含 83 项开发集复核任务，`independent_v1/` 包含 13 项视频隔离批次任务。用浏览器打开各自的 `review.html`，填写复核者代号、判断及理由，导出标签后使用 `scripts/evaluate.py score` 计算指标。详见 `docs/evaluation_protocol.md`。

2026 年 11 月 26 日，成员二完成了独立批次全部 13 项首轮人工复核。归档标签为 `independent_v1/human_review_member2.jsonl`，指标已更新至 `independent_v1/human_progress.json`，原始导出哈希、链接清理与 AI 解释辅助情况见 `independent_v1/human_review_import.json`。结果分析见[人工评价记录](../docs/independent_human_results.md)。开发包 83 项仍待人工填写。

- `tasks.jsonl`：按固定随机种子排列的原文任务。
- `labels_template.jsonl`：空白人工标签，不覆盖。
- `references.json`：算法对象、方法、排名和区间，与原文复核页分开。
- `study_manifest.json`：任务选择、输入版本和文件哈希。
- `human_progress.json`：当前人工评价状态，未填写时不输出最终比例。
- 独立批次另有 `ai_assisted_review.jsonl`、`ai_assisted_metrics.json`，属于 AI 辅助初审，默认人工评价排除它们。
- `independent_v1/algorithm_run/` 保存新批次首次固定参数运行的完整输出，可核对清单中的哈希。原始输入的完整副本见 `data/snapshots/independent_v1.jsonl`。
- `protocols/` 保存采样范围与固定算法参数。

开发集的完整算法输出可以从代码和三份快照重建，因此这里只保留入选评价材料。复核页面、原文和标签涉及不同版本，合并评价时使用任务 ID，不使用行号或显示顺序。

临时草稿、测试标签与浏览器测试截图不作为正式评价记录。最终人工标签应单独保存，明确复核者及日期后再加入仓库，原始算法输出保持不变。
