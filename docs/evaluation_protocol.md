# 成员二评价规范与使用说明

版本：v1，2026 年 11 月 26 日。算法基准为 `4a2f36e`，分析脚本 SHA-256 为 `a46e87cae3f1c9027f512a29e6d74965e3353f61ad86c59eadb8be1085992be4`。本轮保持算法与阈值不变。

## 1. 当前材料

开发评价包位于 `evaluation/development_v1/`，含 49 个去重来源配对和 34 个候选组，共 83 项。来源配对全部纳入。候选组先排除 `variant_of` 非空的项，再按原排名选各批次、各方法前 10 项，数量不足时全取。

独立评价包位于 `evaluation/independent_v1/`，含 3 个来源配对和 10 个全帖候选组，共 13 项。新增片段方法没有生成达到默认门槛的组，其组层指标记为 N/A。

两包的 `tasks.jsonl` 保存原文、来源、账号和时间，`references.json` 保存方法、排名及算法区间，`study_manifest.json` 固定输入与任务哈希。任务 ID 由输入哈希和原评审 ID 共同生成，避免不同快照误用同一标签。

独立批次按视频与三份开发快照隔离，采到 2,988 条评论、2,609 个账号、6 个视频。评论 ID 与视频 ID 的重合数都是 0。它来自原有频道，评论发布时间也可能早于开发样本，不作为时间外推或新推广对象的测试。共同目标中出现了开发样本已有的 Groknavo。

## 2. 如何进行人工复核

用浏览器打开对应包内的 `review.html`，填写复核者代号并选择“人工复核”。先阅读原文，再填写判断和理由。方法、排名及算法高亮不会显示在该页面中。浏览器临时保存填答，完成一部分后应点击“导出当前标签”，保存 JSONL 文件。

页面每项显示评论 ID、账号、视频、时间与原始链接。离线原文只是采集时可见内容，回复上下文不一定完整。证据不足时选择“不确定”或“上下文不足”，写明需要补看的内容。

11 月 27 日已确认由成员一补充第二位人工抽查，使用 `evaluation/second_review_v1/index.html` 中的 26 项任务。第二位复核者使用自己的浏览器草稿，从空白模板记录本人判断，不导入首位复核者标签。样本含 21 项分层随机抽查和 5 项针对性补充，按开发包 21 项、视频隔离批次 5 项分别导出。已有 AI 辅助意见不能代替人工导出，已讨论过的案例注明背景，不将本轮称为完全盲审。不要把同一位复核者的旧导出和新导出一起输入。

AI 辅助意见存入单独的 `ai_assisted_review.jsonl`，类型必须为 `ai_assisted`。正式人工复核前不要导入该文件。页面隐藏方法只是减少提示，不会把已看过的开发样本变成未见测试集。

## 3. 标签定义

**来源关系 `source_relation`：** 两条原文是否共享实质正文。`yes` 表示可直接指认的正文重合，`no` 表示只共享零散普通词或缺乏相应关系，`uncertain` 表示证据不充分。相同界面提示、共同引用也可能有真实文字重合，需要在理由中注明，不将时间先后当作直接复制证据。

**推广语境 `promotion_context`：** `promotional` 表示推荐某对象、宣传收益、引导关注或联系等语境，`ordinary` 表示普通讨论、引用、接梗或对活动的反馈，`uncertain` 表示含义不清。正文出现 promotion、crypto 等单词不自动构成推广。用户抱怨赠品活动地区限制属于普通反馈。

**共同目标 `common_target`：** 成员是否围绕同一具体对象或目标。引用同一个用户名可能取 `yes`，但仍可属于普通讨论。共享 example、running 等普通词不自动取 `yes`。

**上下文 `context_sufficient`：** 当前证据是否足够作出该层判断。取 `no` 或 `uncertain` 时，汇总中的有效性按不确定处理，原始标签仍保留。

**重复证据 `same_activity_as`：** 若另一个任务反映同一活动或同一讨论片段，可以建立关联并在理由中解释。它仅用于记录重复复核负担，不自动把不同账号认定为同一操作者，也不依靠成员重叠自动合并活动。

**新增区间 `gold_added_spans`：** 可选的人工定位。先从后发原文选取新增文字，再与算法比较。区间采用 Python Unicode 字符半开区间 `[start,end)`，按位置排序且不重叠。圈定实质新增正文，包含普通补充。`null` 表示未检查，`[]` 表示已经检查且没有新增词片段。URL 和纯表情另在理由中记录，不作为当前词级定位指标的目标。

每个完成标签须有复核者、类型、三个必要判断项和理由。`status=pending` 不会被视为负例。多个复核者对同一指标存在分歧时，保留争议并按不确定汇总，不由程序多数表决自动裁决。

## 4. 评价口径

来源层分别报告 B1 与 M 的共享正文有效比例、带推广语境的复用比例。配对数与独立后发评论数分开，优先来源和备选来源保留各自身份。

组层按各批次、各方法计算前 K 项的候选质量。有效项要求共同目标成立、推广语境成立、上下文足够。不确定和争议项保留在分母内，确定有效数除以实际入选数形成保守比例。尚未检查完时不输出最终比例。零候选记为 N/A，不能填 0%。

定位层只比较 M 的优先来源，并要求人工确认共享正文、上下文足够且填写了新增区间。指标采用原文 `\\w+` 词区间与标注区间相交得到的词集合，报告词集合 F1 与完全一致情况。多位复核者分别保留结果，不将其重复当作独立评论。尚未圈定的样本不进入定位分母。

重复证据关系单独列出，不把全部候选组当成独立活动。当前 GrokSPX 内的 running、still 子线索就是需要复核的例子。现有数据没有完整的水军真值全集，本轮不计算平台总体召回率或真实机器人准确率。

## 5. 命令与交接

在仓库根目录运行，填写导出标签的真实路径：

```powershell
python scripts/evaluate.py score --study evaluation/development_v1 --labels labels-member2.jsonl --output results/evaluation/development_human.json
python scripts/evaluate.py score --study evaluation/independent_v1 --labels labels-member2-independent.jsonl --output results/evaluation/independent_human.json
```

使用多个 `--labels` 可以输入不同复核者的文件。查看 AI 辅助结果必须显式加 `--reviewer-type ai_assisted`，默认人工评价会排除 AI 标签。

重建开发评价包前，按 README 复跑三份快照，再使用：

```powershell
python scripts/evaluate.py prepare --run results/midterms --run results/focus_control --run results/creator_pilot --output results/review_rebuilt --top-k 10
```

输出目录已存在时会中止，避免覆盖人工工作。分享复核包时保留任务清单与哈希。最终交给成员三的材料应包含经过确认的指标、案例、失败分析和人工复核记录。开发包 83 项和独立批次 13 项的单人首轮人工评价已经完成，开发包另有 44 项区间，结果见[人工评价总报告](evaluation_results.md)。成员二逐项审核、成员一交叉抽查及分歧记录都已完成。11 月 27 日小组确认展示版本，成员二完成了五项分歧裁决，A7 以 `v1.0.0` 固定研究结果，复现入口见[版本说明](../releases/v1.0.0/README.md)。

两个包的当前人工标签分别位于 `evaluation/development_v1/human_review_member2.jsonl` 和 `evaluation/independent_v1/human_review_member2.jsonl`。各包的 `human_progress.json` 保存计算结果，`human_review_import.json` 记录原始导出哈希及复核时的 AI 参与情况。独立包副本清理了链接临时验证参数。开发包的首轮标签与原始导出字节一致，现保存于 `history/member2_first_pass_20261126/`。11 月 27 日的 GROK99K 改判及重复子候选同步记录在 `human_review_revision_20261127.json`，当前文件和指标已更新。空白模板与原始任务保持不变。复算时将上方命令的 `--labels` 指向对应当前文件即可，不同时输入同一复核者的历史标签。

成员一抽查入口为 `evaluation/second_review_v1/index.html`，26 项中有 21 项分层随机抽查和 5 项针对性补充。正式导出已归档，两个批次使用 `score-second-review` 分别计算。结果按随机和补充报告，覆盖共同复核的 26 项。 [复算命令](../evaluation/second_review_v1/README.md) · [一致性汇总](../evaluation/second_review_v1/human_agreement_summary.json)

## 6. 独立采样约定

协议已保存在 `evaluation/protocols/independent_sampling_v1.json`，分析参数位于同目录 `analysis_frozen_v1.json`。四个固定频道，每频道读取最新 20 个上传视频的元数据，排除三份开发快照的 27 个视频后，选择最新两个非直播、至少五分钟的视频。实际符合条件的数量可能少于 8 个。

每视频读取相关性、时间两种排序的首 100 条顶层线程。每种排序选择前四个至少两条回复的线程补采，父评论去重，每线程最多两页。总请求上限 160 次，不按评论内容选择视频、增加页数或更换频道。本次实际调用 54 次，采集状态为 complete。26 个补采线程中 24 个到达末页，其余覆盖状态单独保留。

新数据首次分析完成后，不根据其结果修改本轮阈值。后续若修改规则，另存版本，原始独立结果继续保留。

## 7. 交叉评价后的人工裁决

成员二在对话中逐项确认了五项分歧，决定与原始发言保存在 `evaluation/final_adjudication_v1/decisions.json`。原始两位成员的标签和裁决前一致率不改写。本次属于已有任务的讨论后裁决，没有新增任务或独立盲审。

第 1、2、5 项为普通讨论，第 4 项保留正文复用、推广为否；第 3 项按用户原话记录为“有规模组织抹黑嫌疑”，展示为疑似有组织抹黑。该类别为裁决后的描述性分类，保留嫌疑性质，不加入原推广指标的阳性分子。最终图表读取 `final_adjudicated`，原首轮与裁决前合并评分另作比较。
