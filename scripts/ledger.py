"""Validate the correspondence of translated blocks and source lines."""
from collections import Counter
import json
import re
import unicodedata
from extract import load, digest

KINDS = set("title meta abstract keywords h1 h2 h3 p note ref code fig eq table skip".split())
CN = re.compile(r"[\u3400-\u9fff]")
NUM = re.compile(r"[+−±-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?%?")
SECTION = re.compile(r"^([0-9]{1,3}(?:[.．][0-9]{1,3})*)(?:[.．、](?!\d)\s*|\s+)(.+)$")
PLAIN = re.compile(r"^(?:摘要|关键词|参考文献|引用文献|致谢|作者贡献|利益冲突声明|数据可用性声明|附录.*|补充材料.*)$")


def number_sections(blocks, errors):
    """Use the same printable labels for the page, the outline and the saved edition."""
    path = []
    seen = set()
    for b in blocks:
        if b["kind"] not in ("h1", "h2", "h3"):
            continue
        depth = int(b["kind"][-1])
        title = b["text"]
        if b.get("plain") or PLAIN.fullmatch(title):
            path = path[:depth-1]
            continue
        match = SECTION.match(title)
        if depth > len(path) + 1:
            errors.append(f"{b['src']} 标题跳级，检查 {title} 的上级标题")
            continue
        if match:
            label = [int(v) for v in match[1].replace("．", ".").split(".")]
            if len(label) != depth or label[:-1] != path[:depth-1]:
                errors.append(f"{b['src']} 编号与上级或标题层级不符 {title}")
                continue
            title = match[2].strip()
        else:
            start = path[depth-1]+1 if len(path) >= depth else 1
            label = path[:depth-1] + [start]
        if tuple(label) in seen:
            errors.append(f"{b['src']} 章节编号重复 {label}")
        seen.add(tuple(label))
        b["text"] = ".".join(map(str, label)) + ".\u2002" + title
        path = label


def numbers(text):
    normalized = unicodedata.normalize("NFKC", text).replace("−", "-")
    normalized = re.sub(r"(?<=\d)\s+%", "%", normalized)
    normalized = re.sub(r"(?<=[+\-±])\s+(?=\d)", "", normalized)
    return Counter(NUM.findall(normalized))


def ids(spec, pages):
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("缺少来源行号")
    if spec == "-":
        return []
    out = []
    for token in spec.replace(",", " ").split():
        m = re.fullmatch(r"(\d+)\.(\d+)(?:-(\d+))?", token)
        if not m:
            raise ValueError(f"行号 {token} 应写成 1.4-9 或 1.4")
        n, start, end = m.groups()
        a, b = int(start), int(end or start)
        if not 1 <= int(n) <= len(pages) or not 1 <= a <= b <= len(pages[int(n)-1]["lines"]):
            raise ValueError(f"无效行号 {token}")
        out.extend(f"{int(n)}.{i}" for i in range(a, b + 1))
    return out


INLINE = {"p", "abstract", "keywords", "meta", "note", "ref", "fig", "table"}
STYLES = {"bold", "italic", "lead"}


def check_runs(kind, runs):
    """A flat list of literal text fragments. No markup, nesting or user styles."""
    if kind not in INLINE or not runs:
        raise ValueError("此类型不支持行内样式，或片段列表为空")
    for i, run in enumerate(runs):
        if (not isinstance(run, dict) or not isinstance(run.get("text"), str)
                or not run["text"] or set(run) - {"text"} - STYLES
                or any(type(run[k]) is not bool for k in STYLES if k in run)):
            raise ValueError("样式片段须有非空 text，其他字段仅限布尔 bold、italic、lead")
        if run.get("lead") and (i or kind != "p" or not run["text"].strip()
                                or not (run.get("bold") or run.get("italic"))):
            raise ValueError("段内小标题 lead 只用于段首有强调样式的正文片段")
    if runs[0].get("lead"):
        body = [r for r in runs[1:] if r["text"].strip()]
        if not body:
            raise ValueError("段内小标题后缺少正文")
        if runs[0].get("bold") and all(r.get("bold") for r in body):
            raise ValueError("段内小标题之后不能整段加粗")
    return "".join(r["text"] for r in runs)


def style_warnings(keys, lines, item):
    if item["kind"] not in INLINE or not keys:
        return []
    source = [s for key in keys for s in lines[key].get("spans", []) if any(c.isalnum() for c in s["text"])]
    target = [s for s in item.get("runs", []) if s["text"].strip()]
    issues = []
    for attr, label in (("bold", "粗体"), ("italic", "斜体")):
        marked = [s.get(attr, False) for s in source]
        rendered = [s.get(attr, False) for s in target]
        if not any(marked):
            continue
        if not any(rendered):
            issues.append(f"原文有{label}，译文未标注，请目读核对")
        elif not all(marked) and all(rendered):
            issues.append(f"原文仅局部{label}，译文整段{label}，请核对范围")
        elif item["kind"] == "p" and marked[0] and not all(marked) and not rendered[0]:
            issues.append(f"段首{label}可能丢失，请核对段内小标题")
    return issues


def check_row(row, pages, lines):
    if not isinstance(row, list) or not 3 <= len(row) <= 5:
        raise ValueError("每行应为 [来源,类型,内容,可选参数…]")
    src, kind, text, *extra = row
    keys = ids(src, pages)
    runs = text if isinstance(text, list) else None
    if runs is not None:
        text = check_runs(kind, runs)
    if kind not in KINDS or not isinstance(text, str):
        raise ValueError(f"类型或文本有误 {kind}")
    if not keys and kind not in ("fig", "eq", "table", "note", "p", "h1", "h2", "h3"):
        raise ValueError("该类型需要来源行号")
    raw = " ".join(lines[key]["text"] for key in keys)
    item = dict(src=src, kind=kind, text=text.strip())
    if runs is not None:
        # Preserve intentional whitespace between translated fragments.
        item.update(text=text, runs=runs)
    warnings = style_warnings(keys, lines, item)
    if runs is None and text == "=" and kind in ("ref", "meta"):
        text = item["text"] = raw
    if not text.strip() and kind != "eq":
        raise ValueError("缺少内容或略过原因")
    if any(s in text for s in ("〔原页待目读〕", "\ufffd", "TODO", "待翻译")):
        raise ValueError("未完成或存在乱码")
    target = text
    if kind in ("fig", "eq"):
        if len(extra) not in (1, 2) or not isinstance(extra[0], list) or len(extra[0]) != 5:
            raise ValueError("需要 [原页,x0,y0,x1,y1]，单位为原页预览像素")
        coords = extra[0]
        if not all(type(v) is int for v in coords) or not 1 <= coords[0] <= len(pages):
            raise ValueError("裁切页码或坐标有误")
        n, x, y, r, b = coords
        p = pages[n-1]
        if not 0 <= x < r <= p["width"] or not 0 <= y < b <= p["height"]:
            raise ValueError("裁切范围越界")
        width = extra[1] if len(extra) == 2 else (min(100, max(30, round((r-x)/6))) if kind == "eq" else 100)
        if type(width) is not int or not 10 <= width <= 100:
            raise ValueError("宽度应为整数百分比 10–100")
        item.update(crop=coords, width=width)
        if keys and not any(k.startswith(f"{n}.") for k in keys):
            warnings.append("图文页码不同，请核对")
    elif kind == "table":
        if len(extra) != 1 or not isinstance(extra[0], list) or len(extra[0]) < 2:
            raise ValueError("表格需要表头和数据")
        data = extra[0]
        if any(not isinstance(r, list) or not r or len(r) != len(data[0])
               or not all(isinstance(c, str) for c in r) for r in data):
            raise ValueError("各行列数须一致，单元格须为字符串")
        item.update(rows=data)
        target += " " + " ".join(" ".join(r) for r in data)
    elif kind == "title":
        if len(extra) > 1 or (extra and not isinstance(extra[0], str)):
            raise ValueError("标题的可选项是原文标题")
        item.update(original=extra[0] if extra else raw)
    elif kind in ("h1", "h2", "h3", "p") and extra == ["plain"]:
        item["plain"] = True
    elif extra:
        raise ValueError("该类型无需额外参数")
    if kind in {"title", "abstract", "keywords", "p", "note", "h1", "h2", "h3", "table", "fig"}:
        if not CN.search(target):
            raise ValueError("缺少中文译文，专名或公式可在中文上下文中保留")
        if len(raw) > 300 and len(target) < len(raw) * 0.16 and kind not in ("fig", "table"):
            warnings.append("译文偏短，请核查是否概括或漏句")
        if kind != "fig" and keys:
            a, b = numbers(raw), numbers(target)
            if a != b:
                warnings.append(f"数字差异 原文独有 {dict(a-b)} 译文独有 {dict(b-a)}")
    elif kind == "skip":
        warnings.append("略过 " + text + " ｜ " + raw[:90])
    if not keys:
        warnings.append("无提取行，请目读核对 " + text[:36])
    return keys, item, warnings


def collapse(keys):
    out = []
    last = None
    for k in keys:
        p, i = map(int, k.split("."))
        if last == (p, i-1):
            out[-1] = out[-1].split("-")[0] + "-" + str(i)
        else:
            out.append(k)
        last = p, i
    return " ".join(out)


def ledger(book):
    work = book / "work"
    source = load(work / "source.json")
    if digest(book / "原文.pdf") != source["sha256"]:
        raise ValueError("归档原件已改变，请核对原件")
    pages = [load(work / "pages" / f"{n+1:04}.json") for n in range(source["pages"])]
    lines = {r["id"]: r for p in pages for r in p["lines"]}
    seen, blocks, errors, warnings = {}, [], [], []
    for p in pages:
        if p["method"] == "ocr" or any("spans" not in r for r in p["lines"]):
            warnings.append(f"第 {p['page']} 页为 OCR 或缺少字形数据，请目读核对段内标题、粗体和斜体")
    for file in sorted((work / "zh").glob("*.jsonl")):
        for num, line in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            loc = f"{file.name}:{num}"
            try:
                keys, block, issues = check_row(json.loads(line), pages, lines)
            except (TypeError, ValueError) as e:
                errors.append(f"{loc} {e}")
                continue
            duplicate = []
            for key in keys:
                if key in seen:
                    duplicate.append(key)
                else:
                    seen[key] = loc
            if duplicate:
                errors.append(f"{loc} 重复 {collapse(duplicate)}，首处 {seen[duplicate[0]]}")
            warnings.extend(f"{loc} {block['src']} {i}" for i in issues)
            if block["kind"] != "skip":
                blocks.append(block)
    number_sections(blocks, errors)
    missing = [k for k in lines if k not in seen]
    if missing:
        errors.append("未处理 " + collapse(missing))
    if not blocks or blocks[0]["kind"] != "title" or sum(b["kind"] == "title" for b in blocks) != 1:
        errors.append("首个正文块须为唯一的 title")
    if not any(b["kind"] in {"abstract", "p"} for b in blocks):
        errors.append("缺少正文")
    report = dict(source=source, ocr=[p["page"] for p in pages if p["method"] == "ocr"],
                  source_lines=len(lines), accounted=len(seen), blocks=len(blocks),
                  errors=errors, warnings=warnings)
    return blocks, report
