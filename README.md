# 社交评论中的局部正文复用与推广片段发现

AI3602 数据挖掘课程大作业。当前以**局部正文复用与拼接推广分析**为主线，后续按进度扩展到多账号推荐和联系导流的对话结构。

关注的问题是：一条评论借用了正常讨论的正文，再添加推广内容时，全文相似度可能不足以将它与其他推广评论关联。项目尝试输出“较早的相似正文—后发评论—新增片段”的可检查关系，再结合共同片段、不同账号和短时集中程度筛选候选，帮助复核者定位具体内容。

输出是文本关系及疑似推广活动线索，不是已经证实的机器人、付费水军或共同操作者名单。

## 正式展示版本：v1.0.0

**2026 年 11 月 27 日，小组已确认正式展示版本 `v1.0.0`。** 五项分歧已由成员二在对话中给出最终处理，研究结果按该版本冻结。成员三只负责 poster，复现、指标确认和版本检查由成员一、成员二完成。代码、四份输入快照、固定参数、96 项首轮标签、26 项交叉抽查及五项最终裁决按同一版本归档。

- [冻结说明与复现入口](releases/v1.0.0/README.md)
- [正式绘图数据：首轮、交叉评价、最终裁决与一致性分别保存](releases/v1.0.0/presentation_metrics.json)
- [离线证据页面](releases/v1.0.0/evidence.html)：下载仓库后用浏览器打开。
- [AI 使用说明（草稿）](docs/ai_usage_report.md)：记录选题决策、人工评价和 AI 辅助过程，待小组补充确认。

```powershell
python scripts/reproduce_release.py --verify-only
python scripts/reproduce_release.py --output results/release-verification
```

复现使用已有快照，无需 API 密钥。正式指标以版本标签 `v1.0.0` 为准，后续 poster 可以继续新增提交。

## 早期试跑记录

- **历史探索批次：** 11,694 条评论。局部规则关联到了 43 条独立后发评论，全文 Jaccard 基线关联到 24 条，相同输入和比较范围下多关联 19 条。已知案例参与了方法开发，不能据此报告泛化准确率。
- **新采批次：** 3,401 条评论、2,915 个账号、4 个频道、7 个视频。沿用历史参数，经过原文复核的拼接推广候选为 **0**。唯一局部复用配对是普通汽车赞叹。
- **片段检索的补充结果：** 新批次中 `GROK99K` 涉及 92 条评论、90 个账号，集中在 303 秒内。它支持共同目标片段的检索思路，目前没有找到满足规则的较早正文来源，不能计为拼接推广检出。
- **后续对话扩展：** 找到一条完整的 14 条评论、10 个账号、696 秒的收益陈述—询问—多人推荐—联系导流线程。另一活动涉及 3 个账号、3 个线程，但跨线程复用主要来自单个账号，多账号配合集中在一个线程。

上述条目保留了早期探索的口径，详细过程见 [试跑记录](docs/feasibility.md)。开发批次与后续视频隔离批次的成员二首轮人工评价都已完成，当前结果以[人工评价总报告](docs/evaluation_results.md)为准。11 月 27 日，原复核者重新检查 GROK99K 后改判为推广，关联的 strong 子候选同步标签。科技财经批次 B2 的候选比例为 2/10，两个条目来自同一活动，首轮记录和修改理由另行保留。

## 人工评价进度（截至 2026-11-27）

首轮开发评价已整理为 83 项，另采集了与三份开发快照按视频隔离的 2,988 条评论。成员二完成了新批次全部 13 项人工复核，确认了 1 个局部正文复用与拼接推广配对，全文基线未接受该配对。相关全帖组有 7 条评论、7 个账号、74 秒，只有其中一条具有来源配对支持。全文基线的 2 个配对都属于普通讨论。全帖共同片段候选前 10 组中有 1 组推广、9 组普通讨论，Precision@10 为 10%。新增片段成组结果仍为 0。

开发包 83 项随后完成，成员二累计审核 **96 项**并标出了 **44 个配对的新增区间**。历史主样本的局部方法涉及 43 条独立后发评论，全文基线涉及 24 条，经人工确认后保留 19 条增量。43 个符合预定评分范围的优先来源配对，平均词级 F1 为 0.9835，41 个词集合完全一致。成员二逐项审核已结束，成员一也已完成交叉抽查。

**11 月 27 日已完成第二位人工抽查。** 成员一本人完成 26 项（开发包 21 项、视频隔离批次 5 项）。最终推广判断在随机核心一致 16/21，在补充案例一致 5/5。两份人工导出、分批评分和分歧记录已归档，供成员三制作 poster。 [双人一致性汇总](evaluation/second_review_v1/human_agreement_summary.json)

- [评价规范与操作说明](docs/evaluation_protocol.md)
- [成员二进度、独立实验与交接状态](docs/member2_progress.md)
- [独立批次人工结果、事实核对与复算入口](docs/independent_human_results.md)
- [完整人工评价结果与机器可读汇总](docs/evaluation_results.md)
- [成员一、成员三交接说明](docs/member2_handoff.md)
- 开发复核页面：下载仓库后，用浏览器打开 `evaluation/development_v1/review.html`（83 项首轮已完成）。
- 独立批次复核页面：`evaluation/independent_v1/review.html`（13 项首轮已完成，页面保留为原任务入口）。
- 成员一抽查入口：`evaluation/second_review_v1/index.html`（26 项，原定随机核心 21 项，针对性补充 5 项）。

页面支持填写、暂存、导出和导入 JSONL 标签。人工标签与 AI 初审分别保存，空白模板保持原样。本轮人工复核曾参考 AI 的名称和语境解释，记录为有辅助的单人实际复核。A5 首轮评价、第二位成员抽查、五项裁决及 A7 版本冻结已完成。未标注的范围保留未评价状态，不再追加成员二审核。

## 使用入口

需要 Python 3.10 或更新版本。已在 Python 3.12.7 和 requests 2.32.4 环境验证。

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

采集脚本使用 YouTube Data API v3，密钥只在本机输入，不放进代码或提交文件。Windows 交互入口为：

```powershell
.\scripts\start_collection.ps1
```

对应 Python 采集脚本为 `scripts/collect_youtube.py`。采集范围、原始响应及输入清单保存在本机数据目录。分析入口为：

```powershell
python scripts/analyze_reuse.py --input data/snapshots/midterms.jsonl --output results/midterms
```

仓库附带四份关键的规范化输入，可直接运行以上示例。将输入改为 `data/snapshots/focus_control.jsonl`、`data/snapshots/creator_pilot.jsonl` 或 `data/snapshots/independent_v1.jsonl`，并指定不同输出目录，即可分析其余批次。自行采集的数据仍可使用 `--input data/raw/<batch>/posts.jsonl --output results/run`。输入至少应有评论 ID、正文、账号 ID、发布时间和来源信息。按评论 ID 去重，保留原文，分析结果写入指定目录。

可用 `--config config.json` 覆盖默认参数，配置键和值见 `summary.json` 的 `parameters`。`--window` 优先于配置中的 `window_records`。时间字段须带时区并与 `created_unix` 一致，冲突的重复 ID 会报告行号并中止。对同一 ID 的兼容记录，优先保留来源字段更完整的一条。

分析结果包括全部配对、原文区间、去重候选组和盲审材料。生成离线证据页面时，重复指定 `--run` 可在一页展示多个输入批次。

```powershell
python scripts/render_review.py --run results/midterms --output results/evidence.html
```

结果字段、人工复核交接和本轮实现记录见 [结果说明](results/README.md) 与 [算法与工程过程记录](docs/development_log.md)。

## 仓库与数据范围

仓库保存分析与采集代码、项目文档、经过选择的结果说明及以下四份规范化数据快照，**不是全部自采数据的集合**：

| 文件 | 评论数 | 用途 |
|---|---:|---|
| `data/snapshots/midterms.jsonl` | 11,694 | 历史方法开发样本 |
| `data/snapshots/focus_control.jsonl` | 5,544 | 普通讨论对照 |
| `data/snapshots/creator_pilot.jsonl` | 3,401 | 新采样本 |
| `data/snapshots/independent_v1.jsonl` | 2,988 | 固定参数下的视频隔离批次 |

`data/snapshots/manifest.json` 记录来源、文件哈希和采集范围。完整 API 响应与历次大规模历史数据继续保存在本机旧工作目录，不随 Git 上传。后续采集输出的 `data/raw/` 由 Git 忽略。

当前输入来自自行采集的公开评论，没有将外部标注水军数据集作为本轮输入。发布或提交结果前，检查原始数据范围、密钥、个人路径及未必要公开的账号信息。私有仓库也不用于保存 API 密钥。

- [项目计划与三人分工](docs/project_plan.md)
- [试跑结果与证据边界](docs/feasibility.md)
- [YouTube Data API 文档](https://developers.google.com/youtube/v3)
- [评论线程接口](https://developers.google.com/youtube/v3/docs/commentThreads/list)
- [回复接口](https://developers.google.com/youtube/v3/docs/comments/list)

## 三人分工

**成员一负责算法与工程。** 完成相似度基线、局部复用检测、片段聚合与统一分析入口，整理可复现代码和运行说明。

**成员二负责数据与评估。** 固定采样范围，补全上下文，建立人工复核规范，完成独立批次评价和误报分析。

**成员三只负责 poster。** 使用已确认的指标、案例和图表素材完成海报内容编排与视觉制作；复现、人工评价、版本验证、演示和提交整理由成员一、成员二负责。

任务定义、候选边界和最终结论由三人共同确认。第三位成员在主要结果稳定后开展海报与复现工作。
