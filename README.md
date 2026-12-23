# paper-reader-zh

一个面向 Codex 的论文中文阅读 Skill：将英文论文 PDF（包括扫描版）识别、完整翻译，并重排成可检索、便于长期阅读的简体中文学术 PDF。

A Codex skill for full Chinese paper translation and searchable, single-column PDF reflow.

## 功能

- 本地 PDF 文字提取与按需 OCR，保存原页和带坐标的来源记录。
- 由当前 Codex 会话逐段翻译，不需要额外的翻译 API 密钥。
- 保留原文题名、作者、章节、图表、公式、附录与参考文献；正文不加入解读或摘要。
- Typst 黑白单栏 A4 排版、分级书签、三线表，保留原图的信息性颜色。
- 译文覆盖检查、数值与图表核对、逐页渲染校样、可搜索性检查和带哈希的独立归档。

## 安装

将仓库克隆到 Codex 用户 Skill 目录（Windows PowerShell）：

```powershell
git clone https://github.com/omoPuck/paper-reader-zh.git "$HOME/.codex/skills/paper-reader-zh"
```

macOS/Linux 可使用相同路径：

```bash
git clone https://github.com/omoPuck/paper-reader-zh.git ~/.codex/skills/paper-reader-zh
```

推荐 Python 3.12。首次执行时脚本会创建独立的本地 Python 环境并安装依赖。建议系统安装 Noto Serif SC、Noto Sans SC 和 Libertinus Serif 等字体；Windows 支持系统宋体和微软雅黑回退。当前流程在 Windows 上经过论文实测，其他环境需要自行确认字体与依赖兼容性。

## 使用

在 Codex 中输入：

> 使用 $paper-reader-zh 完整翻译这篇论文，保留图表和公式，生成中文阅读版 PDF，并归档。

附上有权处理的 PDF，或提供合法可访问的原文链接。Skill 会从原件建立书目、读取带行号的原文，根据 `references/blocks.md` 写入译稿，再执行检查、排版和发布。

也可手动运行本地工具（PowerShell）：

```powershell
$tool = Join-Path $HOME ".codex/skills/paper-reader-zh/scripts/paper.py"
python $tool setup
python $tool prepare "原稿.pdf" --library "论文库"
# 将 $book 设置为 prepare 输出的 BOOK 路径：
python $tool read $book 1
# 由 Codex 写入 work/zh 下的译稿后：
python $tool check $book
python $tool render $book
# 逐页核对校样后才发布：
python $tool publish $book --review "填写实际复核结论"
```

脚本不独立生成译文，也不会在未校对的情况下保证翻译质量。覆盖检查证明原文记录有对应去向，不等同人工译审。

## 结构

- `SKILL.md`：工作流程与质量要求
- `references/blocks.md`：译稿格式与示例
- `scripts/`：提取、检查、排版与归档
- `assets/reader.typ`：阅读版 Typst 模板
- `agents/openai.yaml`：Skill 元数据

## 关于隐私、原著与许可

本仓库仅发布 Skill 源代码、模板和文档，不包含任何私人论文原件、译本、工作目录或 API 密钥。PDF 文件由本地工具处理；当前 Codex 会话负责翻译，请按照所使用服务的数据处理设置及原著权利条件使用。仅处理有权翻译的作品，发布译本时须遵守原著许可及署名要求。

本项目采用 [GNU AGPL-3.0](LICENSE)。依赖项保留各自的许可证；尤其是 [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html) 提供 AGPL 或商业许可，集成和再分发必须遵守相应条款。第三方字体不随仓库分发。
