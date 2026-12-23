"""Local entry point. Run with the system Python, including from paths with spaces."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv

HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "paper-reader-zh"
ENV = CACHE / "venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
sys.dont_write_bytecode = True


def launch():
    parser = argparse.ArgumentParser(description="论文中文阅读版 · 本地识别、排版与归档")
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("setup", help="在用户缓存中安装或修复依赖")
    prep = subs.add_parser("prepare", help="保存原件，逐页提取文本并生成坐标预览")
    prep.add_argument("source", type=Path)
    prep.add_argument("--library", type=Path, default=Path("论文库"))
    group = prep.add_mutually_exclusive_group()
    group.add_argument("--ocr", help="强制重新识别指定页，如 2,4-6 或 all")
    group.add_argument("--native", help="改用原生文字层，如 1-3 或 all")
    for cmd, help_text in [("read", "显示原文和行号"), ("check", "检查覆盖和疑点"),
                           ("render", "排版，导出校样和检查报告"), ("publish", "确认已检查校样并归档")]:
        sub = subs.add_parser(cmd, help=help_text)
        sub.add_argument("book", type=Path)
        if cmd == "read":
            sub.add_argument("pages", nargs="?", default="1")
        if cmd == "publish":
            sub.add_argument("--review", required=True, help="记录已核对的事项和剩余限制")
    args = parser.parse_args()
    if args.cmd == "setup" or not PY.is_file():
        if not PY.is_file():
            venv.create(ENV, with_pip=True)
        subprocess.run([str(PY), "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "-r", str(HERE / "requirements.txt")], check=True)
        if args.cmd == "setup":
            return
    if Path(sys.prefix).resolve() != ENV.resolve():
        raise SystemExit(subprocess.call([str(PY), "-B", "-X", "utf8", str(Path(__file__).resolve()),
                                          *sys.argv[1:]]))
    from extract import prepare, read
    if args.cmd == "prepare":
        prepare(args)
    elif args.cmd == "read":
        read(args)
    else:
        from edition import edition
        edition(args)


if __name__ == "__main__":
    try:
        launch()
    except (ValueError, FileNotFoundError, FileExistsError, PermissionError) as err:
        sys.exit(str(err))
