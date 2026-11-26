# 较早正文检索范围诊断

本实验在视频隔离批次已被查看和人工审核之后开展，用来解释 Groknavo 候选组的来源覆盖缺口。输入仍为原来 2,988 条评论，没有新采数据。先保存 `source_scope_protocol.json`，再运行两种扩大检索范围的配置。相似度、文本长度、账号限制和成组条件保持原值。

原来的 500 条窗口、24 小时时间范围得到 1 个局部来源配对，没有新增片段组。将窗口扩大到 2,988 条、保持 24 小时后，得到 3 个局部配对和 1 个新增片段组。该组涉及 3 个账号，跨度 59 秒。继续把时间范围扩大到 30 天，局部配对仍为 3 个。

增加的两条来源分别距后发评论 503 条和 501 条记录，时间差为 68,241 秒和 68,170 秒，都小于 24 小时。原窗口包含当前记录及此前 499 条，因此这两个来源在当前窗口之外。两个配对的字符片段覆盖率与词覆盖率都是 1.0，全文 Jaccard 分别为 0.640000 和 0.612903，仍低于 0.70。

这解释了两个具体漏配的来源。其余四条组内评论在扩大范围后仍没有符合当前规则的来源，不据此推断它们一定没有借用其他内容。新增配对及成组结果属于事后诊断，未被自动计入人工确认数量。

`source_scope_results.json` 保存三种范围的参数、计数、来源配对、组成员与原文证据，并记录运行清单哈希。完整算法输出可在仓库根目录复现到本机 `results/`：

```powershell
python scripts/analyze_reuse.py --input data/snapshots/independent_v1.jsonl --output results/source_scope_v1/all_records_24h --config evaluation/diagnostics_v1/all_records_24h.json
python scripts/analyze_reuse.py --input data/snapshots/independent_v1.jsonl --output results/source_scope_v1/all_records_30d --config evaluation/diagnostics_v1/all_records_30d.json
```

首次固定方案及人工指标继续保存在 `evaluation/independent_v1/`，本实验没有覆盖它们。
