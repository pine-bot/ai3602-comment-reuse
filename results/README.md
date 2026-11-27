# 实验输出

此目录保存程序生成的指标、候选配对、片段排名和复核材料。输出可通过代码和输入快照重建，默认不进入 Git。

正式冻结入口为 `releases/v1.0.0/README.md`。该版本归档摘要、来源配对、原文区间、离线证据和全部派生输出的哈希；完整输出通过 `python scripts/reproduce_release.py --output results/release-verification` 重建。

例如：

```powershell
python scripts/analyze_reuse.py --input data/snapshots/midterms.jsonl --output results/midterms
```

已完成试跑的结论见 `docs/feasibility.md`。后续正式实验应同时记录代码版本、输入哈希、参数、运行环境与复核方式。

## 结果与复核交接

| 文件 | 内容 |
|---|---|
| `run_manifest.json`、`summary.json` | 输入与输出哈希、分析脚本版本、有效参数、环境、耗时、内存及计数。每次运行完成后核对清单中的输出哈希。 |
| `pairs.jsonl` | B1 的全文配对和 M 的全部局部配对。每个局部配对含来源排序和选择状态，优先配对另列备选与接近备选的 ID。 |
| `fragments.jsonl` | 按 `pair_id` 关联局部配对，分别记录较早文本和后发文本的共享区间，以及后发文本的新增区间。原文位置使用 Python Unicode 码点的半开区间 `[start, end)`。URL 单独保留，新增区间按通过长度阈值的词段输出。 |
| `activities.jsonl` | B2 的全帖组和 M 的新增片段组。`ids` 是代表片段的全批成员，`burst_ids` 是去重用的时间段成员。别名保留各自的全批成员。`source_pair_ids` 表示成员已有优先来源，`supporting_pair_ids` 进一步要求组片段出现在新增内容中。 |
| `review_blind.jsonl`、`review_map.jsonl` | 前者含全部待核查配对及候选组的原文，按稳定评审 ID 排序。后者在提交标签后用于回连方法、组排名和算法对象。 |
| `residual_ranking_all_sources.json` | 来源选择前的新增片段排名，用于与优先来源版本比较。原有 `baseline_pairs.json`、`local_reuse_pairs.json`、两个片段排名及 `review_samples.json` 也继续导出。 |

成员二可为 `source_pair` 记录来源关系有效性、推广语境和人工圈定区间，为 `candidate_group` 记录共同目标、推广语境及不确定项。人工标签单独维护，可将候选排名按 `review_id` 回连计算各方法指标。变体组保留在完整输出中，按活动汇总时使用 `variant_of` 为空的组。组内 Jaccard 对时间段成员分别统计全部配对和跨账号配对，字符分片集合的并集为空时跳过该配对。

`runtime_seconds` 表示解析、匹配、聚合和原文映射所用的墙钟时间。运行清单另记录含导出的时间。两者均为单次运行的观察值。安装 `psutil` 时记录导出前当前 RSS，平台支持时另记峰值工作集。
