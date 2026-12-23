"""Typeset validated data, inspect the resulting PDF, and publish a reviewed version."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import unicodedata

import pymupdf as pdf
import typst
from PIL import Image, ImageDraw
from extract import digest, load, save
from ledger import CN, ledger

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "reader.typ"


def fingerprint(blocks, report):
    payload = json.dumps([blocks, report, digest(TEMPLATE)], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def make_assets(book, proof, blocks, report):
    with pdf.open(book / "原文.pdf") as doc:
        for idx, b in enumerate(blocks):
            if "crop" not in b:
                continue
            n, x, y, r, tail = b["crop"]
            page = doc[n-1]
            unit = page.rect.width / 1000
            region = pdf.Rect(*(i*unit for i in (x, y, r, tail))) & page.rect
            zoom = min(5, 2600 / max(region.width, region.height))
            pix = page.get_pixmap(matrix=pdf.Matrix(zoom, zoom), clip=region, alpha=False)
            b["file"] = f"crop-{idx:04}.png"
            pix.save(str(proof / b["file"]))
            # A4 with a 160 x 249 mm text area. Reserve 35 mm for the caption.
            limit = int(100 * 214 * pix.width / (160 * pix.height))
            if b["width"] > limit:
                b["width"] = limit
                report["warnings"].append(f"{b['src']} 高图已缩至 {limit}%，检查图中文字")
            if b["width"] < 10:
                raise ValueError(f"{b['src']} 请拆分过高的插图")


def proofread(proof, blocks, report):
    previews = proof / "pages"
    previews.mkdir(exist_ok=True)
    content = []
    sheet = None
    with pdf.open(proof / "draft.pdf") as doc:
        report["pdf_pages"] = len(doc)
        toc = doc.get_toc()
        report["bookmarks"] = len(toc)
        outline = [(int(b["kind"][-1]), "".join(b["text"].split()))
                   for b in blocks if b["kind"] in ("h1", "h2", "h3")]
        if [(level, "".join(title.split())) for level, title, _ in toc] != outline:
            report["errors"].append("PDF 书签与正文标题层级或编号不一致")
        for i, p in enumerate(doc):
            txt = unicodedata.normalize("NFKC", p.get_text())
            content.append(txt)
            inside = [r for r in p.get_text("blocks") if r[1] >= 40 and r[3] <= p.rect.height-37]
            if not inside and not p.get_image_info():
                report["errors"].append(f"译本第 {i+1} 页疑似空白")
            if "\ufffd" in txt or "\x00" in txt:
                report["errors"].append(f"译本第 {i+1} 页有异常字符")
            if any(r[0] < 32 or r[2] > p.rect.width-32 or r[3] > p.rect.height-7
                   for r in p.get_text("blocks")):
                report["warnings"].append(f"译本第 {i+1} 页检查边距或过长文本")
            pix = p.get_pixmap(matrix=pdf.Matrix(2, 2), alpha=False)
            pix.save(str(previews / f"{i+1:04}.png"))
            if i % 9 == 0:
                sheet = Image.new("RGB", (1020, 1500), "#e6e6e6")
            tile = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            tile.thumbnail((320, 456))
            x, y = (i % 3)*340+10, (i % 9 // 3)*500+10
            sheet.paste(tile, (x, y))
            ImageDraw.Draw(sheet).text((x, y+460), str(i+1), fill="#333333", font_size=17)
            if i % 9 == 8 or i+1 == len(doc):
                sheet.crop((0, 0, 1020, y+490)).save(previews / f"contact-{i//9+1:03}.png")
    expected = "\n".join(b["text"] + "".join("".join(r) for r in b.get("rows", [])) for b in blocks)
    actual = Counter(CN.findall("".join(content)))
    lost = Counter(CN.findall(unicodedata.normalize("NFKC", expected))) - actual
    if lost:
        report["errors"].append(f"PDF 无法回读部分中文，检查字体或溢出 {str(dict(lost))[:240]}")


def render(book, blocks, report, stamp):
    proof = book / "work" / "proof"
    proof.mkdir(exist_ok=True)
    make_assets(book, proof, blocks, report)
    save(proof / "layout.json", blocks)
    shutil.copyfile(TEMPLATE, proof / "reader.typ")
    try:
        body, warnings = typst.compile_with_warnings(str(proof / "reader.typ"), root=str(proof))
    except typst.TypstError as err:
        raise ValueError(getattr(err, "diagnostic", None) or str(err)) from err
    for w in warnings:
        msg = str(w)
        report["warnings"].append(msg)
        if "missing glyph" in msg or "does not contain" in msg:
            report["errors"].append(msg)
    draft = proof / "draft.pdf"
    draft.write_bytes(body)
    proofread(proof, blocks, report)
    report.update(stamp=stamp, pdf_sha256=digest(draft))
    save(proof / "review.json", report)
    print("校样", draft, "\n逐页预览和缩略图", proof / "pages", report["pdf_pages"], "页")


def publish(book, stamp, review, title):
    proof = book / "work" / "proof"
    draft = proof / "draft.pdf"
    report = load(proof / "review.json")
    if stamp != report["stamp"] or digest(draft) != report["pdf_sha256"] or report["errors"]:
        raise ValueError("译稿、模板或校样已变化，或仍有排版错误。重新 render 并复核。")
    if not review.strip():
        raise ValueError("请记录目读核验结果")
    # Never overwrite an older reading copy, even after the translation changes.
    version = 1
    while True:
        suffix = "" if version == 1 else f"-v{version}"
        target = book / f"中文阅读版{suffix}.pdf"
        manifest = book / f"归档{suffix}.json"
        if not target.exists() and not manifest.exists():
            break
        if target.is_file() and manifest.is_file():
            try:
                previous = load(manifest)
            except (UnicodeError, json.JSONDecodeError):
                previous = {}
            if (isinstance(previous, dict) and previous.get("stamp") == stamp
                    and digest(target) == previous.get("pdf_sha256")):
                print("已归档", target)
                return
        version += 1
    with target.open("xb") as f:
        f.write(draft.read_bytes())
    report.update(title=title, file=target.name, review=review.strip(),
                  created=datetime.now(timezone.utc).isoformat())
    save(manifest, report)
    print("已归档", target, "\n记录", manifest)


def edition(args):
    book = args.book.resolve()
    blocks, report = ledger(book)
    stamp = fingerprint(blocks, report)
    print(f"原文行 {report['accounted']}/{report['source_lines']}，排版块 {len(blocks)}")
    if not report["errors"]:
        if args.cmd == "render":
            render(book, blocks, report, stamp)
        if args.cmd == "publish":
            publish(book, stamp, args.review, blocks[0]["text"])
            return
    save(book / "work" / "check.json", report)
    for key in ("errors", "warnings"):
        for msg in report[key][:35]:
            print(key, msg)
        if len(report[key]) > 35:
            print("全部记录见", book / "work" / "check.json")
    if report["errors"]:
        raise SystemExit(1)
