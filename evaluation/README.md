# 评价与交接材料

`development_v1/` 包含 83 项开发集复核任务，`independent_v1/` 包含 13 项视频隔离批次任务。用浏览器打开各自的 `review.html`，填写复核者代号、判断及理由，导出标签后使用 `scripts/evaluate.py score` 计算指标。详见 `docs/evaluation_protocol.md`。

2026 年 11 月 26 日，成员二完成了开发包 83 项和独立批次 13 项，共 96 项首轮人工复核，另提供了 44 项原文区间。两个包的 `human_review_member2.jsonl` 保存标签，`human_progress.json` 保存评分，`human_review_import.json` 记录导入过程。结果分析见[人工评价总报告](../docs/evaluation_results.md)。成员二逐项审核已结束，成员一也已完成 26 项交叉抽查。小组于 11 月 27 日确认 `v1.0.0`，成员二已完成五项裁决，见[正式版本说明](../releases/v1.0.0/README.md)。

11 月 27 日，原复核者将 GROK99K 主组改判为推广，先前标为同一活动的 strong 子候选随之同步。开发包当前标签、指标及汇总已更新，首轮文件保存在 `development_v1/history/member2_first_pass_20261126/`，裁决与关联同步分别记录于 `development_v1/human_review_revision_20261127.json`。请使用当前文件复算，不把历史导出与当前标签一起输入评分。

同日由成员一本人完成 26 项第二位人工抽查，作为原 96 项中的共同复核子集。正式人工导出、分批评分和复算命令见 [抽查包说明](second_review_v1/README.md)，两种抽样口径的一致性和分歧记录见 [双人一致性汇总](second_review_v1/human_agreement_summary.json)。

- `member2_summary.json`：成员二首轮指标及状态记录。
- `../releases/v1.0.0/presentation_metrics.json`：正式绘图入口，首轮、裁决前合并评价、最终裁决和一致性分开保存。
- `final_adjudication_v1/`：五项人工裁决、用户原话、原标签和来源哈希。
- `second_review_v1/index.html`：成员一的 26 项空白抽查入口，随机核心与针对性补充分别记录。
- `diagnostics_v1/`：在已查看快照上扩大来源检索范围的事后诊断，与正式固定窗口评价分开。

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
