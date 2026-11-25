# 实验输出

此目录保存程序生成的指标、候选配对、片段排名和复核材料。输出可通过代码和输入快照重建，默认不进入 Git。

例如：

```powershell
python scripts/analyze_reuse.py --input data/snapshots/midterms.jsonl --output results/midterms
```

已完成试跑的结论见 `docs/feasibility.md`。后续正式实验应同时记录代码版本、输入哈希、参数、运行环境与复核方式。
