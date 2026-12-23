# paper-reader-zh 段内字形回归测试

本目录单独提供可公开的原创合成测试。英文原稿、中文译稿、图形和模拟扫描件都由 test_inline.py 在本机生成，不依赖外部论文或在线翻译服务。示例作者和书目均为虚构。合成原文.pdf 与合成样张.pdf 是一次实测的输入和输出，测试不依赖这两份 PDF。脚本按 AGPL-3.0-only 提供。此文件只说明测试，保留仓库原有 README 和许可文件。

## 复现

在本目录打开 PowerShell。使用装有 Skill 依赖的 Python，按实际安装位置设置前两行。测试内部使用 Python assert，请勿启用 -O 或 PYTHONOPTIMIZE。首次运行需要本机已装好依赖和中英文字体。

```powershell
$skill = Join-Path $HOME '.codex/skills/paper-reader-zh'
$py = Join-Path $env:LOCALAPPDATA 'paper-reader-zh/venv/Scripts/python.exe'
$out = Join-Path $env:TEMP ('reader-inline-' + [guid]::NewGuid().ToString('N'))
& $py -B -X utf8 ./test_inline.py $skill $out
if ($LASTEXITCODE -ne 0) { throw '测试未通过，请检查输出及 cli.txt' }
Get-Content -LiteralPath "$out/audit.json" -Encoding UTF8
Get-ChildItem -LiteralPath $out -Recurse -Filter '*.png'
```

测试只接受全新输出目录，成功后打印 PASS synthetic checks。检查提取与阅读提示、译稿校验、排版、书签、字体、跨页顺序、图色、表值及三条横线、公式图及编号、引文、附录、非法数据、错误归档请求、八种首段与 OCR 路径。两条数字警告来自留给自动编号的节号。请对照 PDF 与书签核实 1.1 和 2。

逐页查看 lib/input-*/work/proof/pages 下的 PNG，尤其是图注、公式和段内强调。对照八份 fixture.png 和 scan.pdf。确认无误后，可以输入实际目验记录执行本地合成样张归档回归。

```powershell
$review = Read-Host '输入本次实际目验结果和仍有限制'
& $py -B -X utf8 ./verify_archive.py $skill $out $review
if ($LASTEXITCODE -ne 0) { throw '归档复核未通过' }
```

该脚本只操作本次合成输出，在本地连续执行两次 publish。要求只出现一套中文阅读版与归档记录，原文、校样和成品的 SHA-256 与各自记录一致。

Windows 实测环境为 Python 3.12.10、PyMuPDF 1.27.2.3、typst Python 包 0.15.2、Pillow 13.0.0、rapidocr-onnxruntime 1.4.4。使用 Libertinus Serif、Noto Serif SC、Noto Sans SC 和 Microsoft YaHei 等本机字体。字体回退会改变字形和分页。中文斜体的矩阵断言依赖当前 Typst 实现。跨机器或不同版本出现差异时，应先核实字形、字体与排版。每次生成 PDF 的时间与标识可能变化，哈希只在同一轮内比较。
