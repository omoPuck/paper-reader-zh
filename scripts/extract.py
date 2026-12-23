"""PDF text/OCR to a reviewable, page-local line ledger. Coordinates match the PNGs."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata
from functools import lru_cache

import pymupdf as pdf

OCR_STYLE_NOTE = "OCR 无可靠字形信息，目读核对段内标题、粗体和斜体"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save(path, value):
    stage = path.with_suffix(path.suffix + ".tmp")
    stage.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stage.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def selection(spec, count):
    if spec == "all":
        return list(range(1, count + 1))
    out = set()
    for part in spec.split(","):
        if not re.fullmatch(r"\d+(-\d+)?", part):
            raise ValueError("页码示例 1,3-5 或 all")
        ends = list(map(int, part.split("-")))
        if not 1 <= ends[0] <= ends[-1] <= count:
            raise ValueError(f"页码超出 1–{count}")
        out.update(range(ends[0], ends[-1] + 1))
    return sorted(out)


def styled_spans(spans):
    """Keep PDF hints, including the font behind a space. Match the old stripped line."""
    runs = []
    for span in spans:
        text, font, flags = span["text"], span["font"], span["flags"]
        if not text:
            continue
        # Some PDFs only expose the style in the PostScript name. Never infer it
        # from the wording, punctuation, size or a generic "Medium" name.
        bold = bool(flags & pdf.TEXT_FONT_BOLD or re.search(r"bold|black|heavy", font, re.I))
        italic = bool(flags & pdf.TEXT_FONT_ITALIC or re.search(r"italic|oblique|boldital", font, re.I))
        if not runs:
            text = text.lstrip()
            if not text:
                continue
        runs.append(dict(text=text, font=font, flags=flags, bold=bold, italic=italic))
    while runs:
        runs[-1]["text"] = runs[-1]["text"].rstrip()
        if runs[-1]["text"]:
            break
        runs.pop()
    return runs


def native(page):
    scale = 1000 / page.rect.width
    lines = []
    # Omit embedded image bytes. All boxes must use displayed orientation, including rotated PDFs.
    for block in page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"]).strip()
            if not text:
                continue
            rect = pdf.Rect(line["bbox"]) * page.rotation_matrix
            if rect.intersects(page.rect):
                lines.append({"box": [round(n * scale) for n in rect], "text": text,
                              "spans": styled_spans(line["spans"])})
    return lines


@lru_cache(maxsize=1)
def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=4, inter_op_num_threads=1, max_side_len=2200)


def recognize(page):
    import numpy as np
    scale = min(3.4, 2600 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    result, _ = engine()(img[:, :, ::-1].copy(), use_cls=True, text_score=0.30)
    lines = []
    for poly, text, prob in result or []:
        x, y = zip(*poly)
        coords = (min(x), min(y), max(x), max(y))
        lines.append({"box": [round(float(n) * 1000 / pix.width) for n in coords],
                      "text": text, "confidence": round(float(prob), 3)})
    return lines


def order(lines):
    # Look for two populated bands ending and starting near a clear central gutter.
    # Full-width lines split the page into zones, e.g. a spanning abstract or caption.
    if not lines:
        return [], 1
    lines.sort(key=lambda row: (row["box"][1], row["box"][0]))
    # OCR gives cells on the same baseline slightly different top coordinates.
    grouped = []
    for row in lines:
        if not grouped or row["box"][1] - grouped[-1][0]["box"][1] > 5:
            grouped.append([])
        grouped[-1].append(row)
    lines = [row for band in grouped for row in sorted(band, key=lambda r: r["box"][0])]
    def side(row):
        x, _, r, _ = row["box"]
        return -1 if r <= 506 and x < 470 else 1 if x >= 494 else 0

    counts = [sum(side(row) == s and 140 < row["box"][2]-row["box"][0] < 495
                  for row in lines) for s in (-1, 1)]
    if min(counts) < 3 or sum(counts) < len(lines) * 0.28:
        return lines, 1
    out, zone = [], []
    for row in lines + [None]:
        if row is None or side(row) == 0 or (zone and row["box"][1] - zone[-1]["box"][3] > 35):
            out.extend(sorted(zone, key=side))
            zone = []
            if row and side(row) == 0:
                out.append(row)
            elif row:
                zone.append(row)
        else:
            zone.append(row)
    return out, 2


def inspect_page(page, n, base, forced):
    zoom = 1000 / page.rect.width
    preview = page.get_pixmap(matrix=pdf.Matrix(zoom, zoom), alpha=False)
    preview.save(str(base / f"{n:04}.png"))
    rows = native(page)
    raw = "".join(r["text"] for r in rows)
    bad = sum(c == "\ufffd" or unicodedata.category(c) in {"Co", "Cc"} for c in raw)
    garbled = bad > max(2, len(raw) * 0.02) or "(cid:" in raw
    cover = max([0] + [(pdf.Rect(item["bbox"]) * page.rotation_matrix & page.rect).get_area()
                        / page.rect.get_area() for item in page.get_image_info()])
    auto = garbled or len(raw) < 45 or (cover > 0.60 and len(raw) < 450)
    notes = []
    method = "native"
    if forced == "ocr" or (forced != "native" and auto):
        other = recognize(page)
        if forced == "ocr" or garbled or len("".join(r["text"] for r in other)) > len(raw):
            rows, method = other, "ocr"
        else:
            notes.append("OCR 未增加有效文字，保留文字层")
    if method == "ocr":
        notes.append(OCR_STYLE_NOTE)
    if method == "native" and (garbled or cover > 0.45 or bad):
        notes.append("核对文字层、图片内文字和特殊字符")
    if not rows:
        notes.append("未提取文字，必须看原页")
        rows = [{"box": [0, 0, preview.width, preview.height], "text": "〔原页待目读〕"}]
    rows, cols = order(rows)
    for i, row in enumerate(rows, 1):
        row["id"] = f"{n}.{i}"
    low = [r["id"] for r in rows if r.get("confidence", 1) < 0.9]
    if low:
        notes.append("低置信行 " + " ".join(low))
    item = dict(page=n, method=method, columns=cols, width=preview.width, height=preview.height,
                notes=notes, lines=rows)
    save(base / f"{n:04}.json", item)
    return item


def prepare(args):
    src = args.source.resolve(strict=True)
    sha = digest(src)
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", src.stem).strip(". ")[:62] or "paper"
    book = args.library.resolve() / f"{slug}-{sha[:10]}"
    original = book / "原文.pdf"
    work = book / "work"
    pages = work / "pages"
    with pdf.open(src) as doc:
        if not doc.is_pdf or doc.needs_pass or not len(doc):
            raise ValueError("需要可正常打开且有页面的 PDF")
        forced = "ocr" if args.ocr else "native" if args.native else None
        redo = selection(args.ocr or args.native, len(doc)) if forced else []
        pages.mkdir(parents=True, exist_ok=True)
        (work / "zh").mkdir(exist_ok=True)
        if not original.exists():
            with src.open("rb") as f, original.open("xb") as out:
                shutil.copyfileobj(f, out)
        if digest(original) != sha:
            raise ValueError("原件校验失败，请另选 --library")
        print("BOOK", book, flush=True)
        if redo and any((work / "zh").glob("*.jsonl")):
            raise ValueError("重新识别可能改变行号。先将 work/zh 下的译稿移至备份目录，重识别后重新核对对应行。")
        save(work / "source.json", dict(name=src.name, sha256=sha, pages=len(doc)))
        for n in range(1, len(doc)+1):
            index = pages / f"{n:04}.json"
            if n not in redo and index.exists() and index.with_suffix(".png").exists():
                info = load(index)
            else:
                info = inspect_page(doc[n-1], n, pages, forced if n in redo else None)
            print(f"{n}/{len(doc)} {info['method']} {info['columns']}栏 {len(info['lines'])}行",
                  *info["notes"], flush=True)


def read(args):
    work = args.book / "work"
    for n in selection(args.pages, load(work / "source.json")["pages"]):
        path = work / "pages" / f"{n:04}.json"
        info = load(path)
        print(f"\n{path.with_suffix('.png')}  {info['width']}×{info['height']} {info['method']}",
              *info["notes"])
        if info["method"] == "ocr":
            if OCR_STYLE_NOTE not in info["notes"]:
                print(OCR_STYLE_NOTE)
        elif any("spans" not in r for r in info["lines"]):
            print("旧缓存无字形数据，请对照原页目验")
        for line in info["lines"]:
            print(line["id"], ",".join(map(str, line["box"])), line["text"])
            spans = line.get("spans", [])
            if any((s["bold"] or s["italic"]) and any(c.isalnum() for c in s["text"])
                   for s in spans):
                hints = []
                for s in spans:
                    mode = "+".join(k for k in ("bold", "italic") if s[k])
                    if hints and hints[-1][0] == mode:
                        hints[-1][1] += s["text"]
                    else:
                        hints.append([mode, s["text"]])
                print("  字形提示", json.dumps([v for v in hints if v[0] and v[1].strip()],
                                              ensure_ascii=False))
