# 中英文研究海报 v7

本目录保存采用 v5 排版、替换内部方法代号并突出公式的 v7 海报。两份 PDF 都是 A1 竖版单页，尺寸为 594 × 841 mm。

## 查看与修改

- [中文 PDF](Poster_ZH_v7.pdf) / [中文 TeX](Poster_ZH_v7.tex)
- [英文 PDF](Poster_EN_v7.pdf) / [英文 TeX](Poster_EN_v7.tex)

直接编辑相应 TeX 即可。所有文字、公式、图表、流程图和案例高亮都已经写在 TeX 中，编译不需要原始数据、采集密钥、Python 分析项目或外部图片。

## 编译环境

使用 **XeLaTeX**。已验证环境为 Windows 和 TeX Live 2025，建议安装完整 TeX Live。所用发行版包包括 beamer、beamerposter、ctex、xeCJK、fontspec、soul、TikZ、mathtools、siunitx、qrcode、biblatex、textpos、ragged2e、multicol、roboto 等。

字体使用 Arial、Georgia、Microsoft YaHei（含粗体）和 Segoe UI Emoji，Roboto Slab 来自 TeX Live 的 `roboto` 包，等宽字体为 Latin Modern Mono。系统字体按名称读取，没有写死的个人目录或 TeX 安装路径。系统字体文件没有打包进仓库，编译电脑需安装这些字体；在其他系统或 Overleaf 上需先准备相同字体。为保持 v7 排版，不会自动换成其他字体。

项目自带的模板依赖都在本目录：`tudelft-beamerposter.cls`、`tudelft-poster.sty`、`tudelft-colors.sty`、`tudelft-logo.sty`、`tud-logo.pdf`。`tudelft-fonts.sty` 和 `poster-cjk.sty` 是本项目的字体配置。模板附带的标志资源供模板命令解析，本项目海报没有显示 TU Delft 标志。

## 一次生成中英文 PDF

安装 Python 3，且 `xelatex` 在命令路径中后，在仓库根目录运行：

```powershell
python poster/build.py
```

如果 XeLaTeX 没在命令路径中，可以显式指定安装位置：

```powershell
python poster/build.py --xelatex "C:/texlive/2025/bin/windows/xelatex.exe"
```

将示例路径换成本机实际位置即可。只编译中文时加 `--lang ZH`，只编译英文时加 `--lang EN`。脚本对每份海报编译两次，结果及日志保存到 `poster/build/`，不覆盖本目录中已审阅的 PDF。

也可进入 `poster/`，直接运行两次 `xelatex -no-shell-escape Poster_ZH_v7.tex`，或用 `latexmk -xelatex Poster_ZH_v7.tex`。英文版将文件名换成 `Poster_EN_v7.tex`。当前海报没有引用文献列表，不需要另外运行 Biber。

## 来源和复核

模板上游为 `https://gitlab.com/novanext/tudelft-poster`，本地模板说明记录的提交是 `a34a539`（2026-10-13），文档类版本为 26.2。原始说明保留在 [TEMPLATE_README.md](TEMPLATE_README.md)，模板依赖保留了原注释。

研究统计来自仓库中的 `releases/v1.0.0/presentation_metrics.json`，扩窗结果来自 `evaluation/diagnostics_v1/source_scope_results.json`。本次上传仅整理海报和编译依赖，没有修改算法、标签或研究结果。为便于换机器编译，TeX 只将中文字体声明移到了本目录的字体配置文件中，其余排版和内容保留了 v7 原稿。

2026-11-29 从本目录独立编译了两版海报，检查了编译输入文件和日志。将生成结果与已审阅的 v7 PDF 渲染为 2400 像素预览后，中英文两版的像素都完全一致，且没有文字溢出或缺字警告。
