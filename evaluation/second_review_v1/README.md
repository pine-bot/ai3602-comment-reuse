# 第二位成员抽查包

**11 月 27 日已确认执行，由成员一本人完成。** 当前等待开发包和视频隔离批次的两份正式人工导出。已有 AI 辅助抽查和单个案例的组内裁决不代表整份抽查已经完成，成员二不再追加审核。

用浏览器打开 [index.html](index.html)，填写自己的复核者代号，例如 `member1`。不要导入成员二标签。两个页面分别导出文件，页面中的任务 ID 与原评价包完全相同。

共 26 项：开发包 21 项，视频隔离批次 5 项。其中 21 项来自固定种子的分层随机抽查，5 项为关键案例和口径检查补充。任务清单、抽样方式、父包哈希及页面哈希见 `packet_manifest.json`。新增补充项不会改变原定随机核心。

这里是原评价包的空白子集，不是新的评价总体。导出后使用原包 `evaluation/development_v1` 或 `evaluation/independent_v1` 评分，不用本目录作为 `score --study`。方法、排名、算法区间和首位成员的判断没有嵌入页面。

已讨论过的案例请注明背景，保留本人的实际判断。两份导出分别为 `labels-development_v1-second-review-member1.jsonl`（21 项）和 `labels-independent_v1-second-review-member1.jsonl`（5 项）。双人一致性只针对共同复核项计算，不将 26 项追加到首轮 96 项独立任务数中。

从仓库根目录重建到一个新的目录：

```powershell
python scripts/evaluate.py second-review --study evaluation/development_v1 --study evaluation/independent_v1 --output results/second_review_rebuilt --fraction 0.2 --seed 20261126 --include-task task-015d027188cc9b9cc1b30d86 --include-task task-4ca9bf191ba67f6ee6f77537 --include-task task-90d599d39538c0beae401848 --include-task task-dcb3eb72b940c591c5b6fda4 --include-task task-c560e38250ad5970bd0a8ed2
```

复核页的浏览器草稿与原首轮页面分开，导出文件名包含批次。补充项与随机项在清单中分别记录，一致性报告需要保留这个区别。成员二已经完成首轮审核，这份材料由成员一承担。

两份空白表都完成并导出后，在仓库根目录运行下列命令。将 `--second-labels` 换成各自的实际导出路径。评分命令校验导出与抽查任务清单一致，并在结果的 `second_review.random` 和 `second_review.supplemental` 记录一致性分母与待讨论的任务 ID。

```powershell
python scripts/evaluate.py score-second-review --packet evaluation/second_review_v1/packet_manifest.json --study evaluation/development_v1 --first-labels evaluation/development_v1/human_review_member2.jsonl --second-labels labels-development_v1-second-review-member1.jsonl --output results/evaluation/development_two_reviewers.json
python scripts/evaluate.py score-second-review --packet evaluation/second_review_v1/packet_manifest.json --study evaluation/independent_v1 --first-labels evaluation/independent_v1/human_review_member2.jsonl --second-labels labels-independent_v1-second-review-member1.jsonl --output results/evaluation/independent_two_reviewers.json
```
