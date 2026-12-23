"""SPDX-License-Identifier: AGPL-3.0-only
Standalone, synthetic-only regression. No network, paper, translation service or private data.
Run with the skill's Python and two arguments: skill directory, new output directory.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import pymupdf as pdf
import typst

args = argparse.ArgumentParser()
args.add_argument("skill", type=Path)
args.add_argument("output", type=Path)
opts = args.parse_args()
root = opts.skill.resolve()
dst = opts.output.resolve()
dst.mkdir(parents=True, exist_ok=False)
sys.path.insert(0, str(root / "scripts"))
from extract import load, save, digest, native, order
from ledger import ledger, check_row
from edition import fingerprint, publish, TEMPLATE

def run(*args, ok=True):
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(root/"scripts/paper.py"),
                        *map(str, args)], capture_output=True, encoding="utf-8")
    with (dst/"cli.txt").open("a", encoding="utf-8") as log:
        log.write(p.stdout.replace(str(dst),"<TEST>") + p.stderr.replace(str(dst),"<TEST>"))
    assert (p.returncode == 0) == ok, (p.stdout, p.stderr)
    return p.stdout + p.stderr

def text(s, **kind):
    return dict(text=s, **kind)

def line(page, y, *parts, size=10):
    x = 58
    for part in parts:
        name, val = part if isinstance(part, tuple) else ("Times-Roman", part)
        page.insert_text((x,y),val,fontname=name,fontsize=size)
        x += pdf.get_text_length(val,fontname=name,fontsize=size)
    assert x < 558, (parts, x)

def norm(s):
    return re.sub(r"\s+", "", s)

def spans(p):
    return [s for b in p.get_text("dict",flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]
            for l in b.get("lines",[]) for s in l["spans"]]

def pick(doc, phrase):
    chars = [(c, s) for p in doc for s in spans(p) for c in s["text"] if not c.isspace()]
    hay = "".join(c for c,s in chars)
    at = hay.index(norm(phrase))
    return [s for c,s in chars[at:at+len(norm(phrase))]]

def fontcheck(doc, phrase, bits, mask=18):
    ss = pick(doc, phrase)
    assert all(s["flags"] & mask == bits for s in ss), (phrase,[(s["font"],s["flags"]) for s in ss])
    return sorted(set((s["font"],s["flags"]) for s in ss))

def to_file(rows, target):
    target.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),"utf8")

def expect_failure(fun):
    try:
        fun()
    except ValueError:
        return
    raise AssertionError("invalid data accepted")

def demo_source():
    src = pdf.open()
    page = src.new_page(width=600,height=810)
    line(page,55,("Times-Bold","Pulse Windows in a Model Channel"),size=17)
    line(page,82,"A. Example and B. Sample")
    line(page,108,("Times-Italic","Summary")," of synthetic sessions at 4 ms intervals.")
    line(page,132,"Keywords: sampling and delay")
    line(page,164,("Times-Bold","1. Method"),size=14)
    line(page,192,"A reference stream at fixed intervals records only ",("Times-Bold","valid edges"),". A second pass preserves their order.")
    line(page,209,"The counter restarts at each window. The timestamp belongs to the first accepted edge.")
    line(page,226,"The original index is kept so that delayed samples can be traced back to their position [1].")
    line(page,253,("Times-Bold","1.1. Analysis"))
    line(page,278,("Times-Bold","FastPath Header"),"  Only the label is emphasized. The ",("Times-Italic","slope")," may depend on ",("Times-BoldItalic","gain"),".")
    line(page,305,"The same FastPath Header appears here in ordinary text.")
    line(page,330,("Times-Bold","1.1.1. Values"))
    for i in range(4):
        x=96+100*i
        page.draw_rect(pdf.Rect(x,370,x+42,427),color=None,fill=(0.04,0.32,0.82))
        page.draw_rect(pdf.Rect(x+42,400,x+88,427),color=None,fill=(0.88,0.20,0.04))
    line(page,460,("Times-Bold","Figure 1"),"  Blue and red intervals.")
    line(page,489,"Table 1  Time (ms)   Change (%)    4  +0.25%    8  -1.50%    12  0.00%")
    line(page,525,"The difference is computed from the final and initial measurements.")
    line(page,568,"d = b - a                       (1)", size=16)
    line(page,616,"Note 1. The reference has zero delay.")
    line(page,650,"2. Long windows")
    for j in range(2):
        page=src.new_page(width=600,height=810)
        for i in range(16):
            k=j*16+i+1
            line(page,50+i*26,f"At marker {k}, ",("Times-Italic","drift")," is recorded before filtering. The reference is compared with the stored interval.")
    line(page,594,"The token is literal: #panic(\"STOP\") #read(\"missing\") *plain* [x] $a$")
    line(page,620,"References")
    line(page,646,"[1] A. Example. Synthetic channel notes. Example Archive, 2025.")
    line(page,674,"Appendix A. Repeatability")
    line(page,706,"The recorded index and the control label are both required.")
    line(page,733,"for j in range(3): print(j)")
    src.save(dst/"input.pdf")
    src.close()

demo_source()
run("prepare",dst/"input.pdf","--library",dst/"lib")
book=next((dst/"lib").iterdir())
work=book/"work"
data=[load(work/f"pages/{i:04d}.json") for i in range(1,4)]
for page in data:
    assert page["method"]=="native"
    for entry in page["lines"]:
        assert "".join(s["text"] for s in entry["spans"])==entry["text"]
read=run("read",book,"1")
assert "bold+italic" in read and "字形提示" in read and "FastPath Header" in read and "italic" in read
assert [len(p["lines"]) for p in data]==[18,16,22],[(p["page"],[(l["id"],l["text"][:25])for l in p["lines"]])for p in data]
line_map={s["id"]:s for p in data for s in p["lines"]}
assert [a["text"] for a in line_map["1.10"]["spans"] if a["bold"] and not a["italic"]]==["FastPath Header"]
assert any(a["italic"] and a["bold"] for a in line_map["1.10"]["spans"])
long=[]
for i in range(1,33):
    long.extend([text(f"到达标记 {i} 时，先记录"),text("漂移量", italic=True),text("，再做滤波，并将参考值与已存储的间隔比较。")])
literal='#panic("STOP") #read("missing") *plain* [x] $a$'
rows=[
    ["1.1","title","模拟通道的脉冲窗口"],
    ["1.2","meta","="],
    ["1.3","abstract",[text("概述",italic=True),text("　以 4 ms 为间隔观察模拟会话。")]],
    ["1.4","keywords","采样、时延"],
    ["1.5","h1","1 方法"],
    ["1.6-8","p",[text("参考流按固定间隔采样，只记录"),text("有效边沿",bold=True),
      text("。第二次扫描保留原有的先后次序。每个窗口开始时，计数器重新计数。时间戳属于第一个被接受的边沿。"
           "保留原始索引，以便根据记录追溯有延迟的样本原来所在的位置 [1]。")]],
    ["1.9","h2","分析"],
    ["1.10","p",[text("FastPath 标题",lead=True,bold=True),text("　仅标签加粗。"),
       text("斜率 slope",italic=True),text(" 可能取决于"),text("增益 gain",bold=True,italic=True),text("。")]],
    ["1.11","p","这里的 FastPath 标题是同名普通文字。"],
    ["1.12","h3","1.1.1. 数值"],
    ["1.13","fig",[text("图 1",bold=True),text("　蓝色与红色区间。")],[1,134,593,844,729],72],
    ["1.14","table","表 1　时间与变化率",[["时间（ms）","变化率（%）"],["4","+0.25%"],["8","-1.50%"],["12","0.00%"]]],
    ["1.15","p","用终值和初值计算差值。"],
    ["1.16","eq","",[1,76,890,501,970],48],
    ["1.17","note","注 1　参考值的时延为零。"],
    ["1.18","h1","长窗口"],
    ["2.1-16 3.1-16","p",long],
    ["3.17","p",[text("字面量为 "),text(literal)]],
    ["3.18","h1","参考文献"],
    ["3.19","ref","="],
    ["3.20","h1","附录 A　可重复性","plain"],
    ["3.21","p","必须同时保存记录的索引和对照标签。"],
    ["3.22","code","for j in range(3): print(j)"],
]
target=work/"zh"/"001.jsonl"
to_file(rows,target)
run("check",book)
run("render",book)
proof=work/"proof"
report=load(proof/"review.json")
blocks=load(proof/"layout.json")
assert not report["errors"] and report["accounted"]==report["source_lines"]==56
doc=pdf.open(proof/"draft.pdf")
print("render",len(doc),report["warnings"])

body=norm("".join(p.get_text().rstrip().removesuffix(str(p.number+1)) for p in doc))
assert [norm(x[1]) for x in doc.get_toc()]==["1.方法","1.1.分析","1.1.1.数值","2.长窗口","参考文献","附录A可重复性"]
assert [x[0] for x in doc.get_toc()]==[1,2,3,1,1,1]
assert all(norm(t) in norm(doc[n-1].get_text()) for level,t,n in doc.get_toc())
assert len(doc)>=2 and all(594 < p.rect.width < 596 and 841 < p.rect.height < 843 for p in doc)
assert all(b[0]>40 and b[2]<p.rect.width-40 and b[1]>38 and b[3]<p.rect.height-10
           for p in doc for b in p.get_text("blocks"))
pos=0
for b in blocks:
    if b["kind"]=="eq":continue
    v=norm(b["text"])
    pos=body.index(v,pos)+len(v)
assert body.count(norm(literal))==1
assert "PulseWindowsinaModelChannel" in body
assert "[1]A.Example.Syntheticchannelnotes.ExampleArchive,2025." in body
assert "注1参考值的时延为零。" in body
assert "时间（ms）变化率（%）4+0.25%8-1.50%120.00%" in body
assert len(doc[0].get_drawings())==3
for path in doc[0].get_drawings():
    assert abs(path["rect"].height)<1 and path["rect"].width>420
images=doc[0].get_image_info()
assert len(images)==2
for n, (b,info) in enumerate(zip([b for b in blocks if b["kind"] in {"fig","eq"}],images)):
    orig=pdf.Pixmap(proof/b["file"])
    assert orig.width>300
    rect=pdf.Rect(info["bbox"])
    raster=doc[0].get_pixmap(clip=rect)
    if n==0:
        assert rect.y1 < doc[0].search_for("蓝色")[0].y0
        rgb=list(zip(*[iter(raster.samples)]*3))
        assert sum(b>150 and r<70 for r,g,b in rgb)>600
        assert sum(r>180 and b<70 for r,g,b in rgb)>500
    else:
        # The formula is an original raster crop. Both equation and (1) must survive.
        assert any(v<110 for v in raster.samples)
        assert any(raster.pixel(x,y)[0]<160 for y in range(raster.height)
                   for x in range(int(raster.width*0.67),raster.width))
        assert "用终值" in doc[0].get_text()
assert len([p for p in doc if "到达标记" in p.get_text()])>=2
assert re.findall(r"到达标记(\d+)时",body)==[str(i) for i in range(1,33)]
assert any("附录" in p.get_text() and "range(3)" in p.get_text() for p in doc)
assert all(len(p.get_text())>65 for p in doc)
fonts={}
for phrase,bits in (("FastPath 标题",16),("仅标签加粗",0),("slope",2),("gain",18),
                    ("有效边沿",16),("这里的 FastPath 标题是同名普通文字",0)):
    fonts[phrase]=fontcheck(doc,phrase,bits)
# For CJK italics the PDF matrix has a shear; the underlying upright font flags remain upright.
assert sum(p.read_contents().count(b"-0.17632") for p in doc)>=6
cap=pick(doc,"参考流按固定间隔")
assert cap[0]["size"]>25 and cap[1]["size"]<12
p0=doc[0]
capx=cap[0]["bbox"][0]
starts=[s["bbox"][0] for s in spans(p0) if 11.4<s["size"]<11.6 and
        cap[0]["bbox"][1]-3<s["bbox"][1]<cap[0]["bbox"][1]+52 and s["bbox"][0]<130]
assert len(starts)>=3 and all(x>capx+23 for x in starts[:2]) and abs(starts[2]-capx)<1,starts
# Invalid structure or a tampered or incomplete draft must not be silently accepted.
def row(kind, payload, source="1.10"):
    return check_row([source,kind,payload],data,line_map)
bad=[[],["bad"],[{}],[text("")],[text("字",bold=1)],[text("字",italic="yes")],
     [text("字",lead=True)], [text("字",lead=True,bold=True)],
     [text("正文"),text("标题",lead=True,bold=True)], [text("标题",lead=True,bold=True),text("全粗体",bold=True)],
     [text("字",eval="bad")],[text("字",style={"kind":"code"})],[text(["嵌套"])],
     [text("待"),text("翻译")],[text("plain",bold=True)]]
for payload in bad:
    expect_failure(lambda:row("p",payload))
for kind in ("code","eq","skip","title","h2"):
    expect_failure(lambda:row(kind,[text("错误")]))
assert any("原文有粗体" in s for s in row("p","标题　正文")[2])
assert any("整段" in s for s in row("p",[text("无差别加粗",bold=True)])[2])
assert any("段首" in s for s in row("p",[text("标题"),text("正文",bold=True)])[2])
assert any("斜体" in s for s in row("p",[text("标签",bold=True),text("正文")])[2])
assert any("数字差异" in s for s in row("p",[text("样例 9 ms")],"1.3")[2])
assert row("note",[text("说明",italic=True)])[1]["text"]=="说明"
assert check_row(["1.14","table",[text("表 1",bold=True),text("　数值")],[["列头"],["12"]]],data,line_map)[1]["rows"][1]==["12"]
assert row("ref",[text("=")],"3.19")[1]["text"]=="="
assert row("meta",[text("作者",italic=True)],"1.2")[1]["text"]=="作者"
assert any("偏短" in s for s in row("p",[text("一句话")],"2.1-16")[2])
assert any("略过" in s for s in row("skip","页眉")[2])
for malformed,expected in [(rows[:-1],"未处理"),(rows+[rows[-1]],"重复"),
                           (rows[:4]+[["1.5","h3","越级"]]+rows[5:],"跳级")]:
    to_file(malformed,target)
    assert expected in run("check",book,ok=False)
to_file(rows,target)
checked,rep=ledger(book)
stamp=fingerprint(checked,rep)
assert stamp==report["stamp"]
changed=json.loads(json.dumps(checked))
changed[7]["runs"][2]["italic"]=False
assert fingerprint(changed,rep)!=stamp
expect_failure(lambda:publish(book,"bad","test",checked[0]["text"]))
expect_failure(lambda:publish(book,stamp,"  ",checked[0]["text"]))
doc.close()
draft=proof/"draft.pdf"
buf=draft.read_bytes()
try:
    draft.write_bytes(buf+b"changed")
    expect_failure(lambda:publish(book,stamp,"test",checked[0]["text"]))
finally:
    draft.write_bytes(buf)
run("check",book)
# Additional isolated layout fixtures exercise both legacy rows and styled first paragraphs.
long_s="反复测量时按原顺序记录每个样本，使用相同的窗口进行比较。"*6
def fixture(label, payload, plain=False):
    old_pages=[{"lines":[{"id":"1.1","text":"Measurement"}]}]
    entry=["1.1","p",payload]+(["plain"] if plain else [])
    _,block,_=check_row(entry,old_pages,{"1.1":old_pages[0]["lines"][0]})
    f=dst/label
    f.mkdir()
    save(f/"layout.json",[dict(kind="title",text="独立校样",original=""),block])
    b=typst.compile(TEMPLATE.read_bytes(),root=str(f))
    (f/"fixture.pdf").write_bytes(b)
    t=pdf.open(stream=b,filetype="pdf")
    assert len(t)==1
    t[0].get_pixmap(matrix=pdf.Matrix(1.3,1.3),clip=pdf.Rect(45,50,550,293)).save(f/"fixture.png")
    return t
old=fixture("legacy","测试"+long_s)
assert pick(old,"测试")[0]["size"]>25
plain=fixture("plain","pH 值"+long_s,True)
assert pick(plain,"pH")[0]["size"]<12
short=fixture("short","仅短句。")
assert pick(short,"仅短句")[0]["size"]<12
special=fixture("symbol","α 通道"+long_s)
assert pick(special,"α通道")[0]["size"]<12
latin=fixture("latin","signal "+long_s)
assert pick(latin,"Signal")[0]["size"]>35
lead=fixture("lead",[text("输入层",bold=True,lead=True),text("　"+long_s)])
assert pick(lead,"输入层")[0]["size"]<12
fontcheck(lead,"输入层",16)
fontcheck(lead,"反复测量",0)
sensitive=fixture("case",[text("iPhone FFT",italic=True),text("　"+long_s)],True)
fontcheck(sensitive,"iPhone FFT",2)
cross=fixture("split",[text("开头"),text(long_s,bold=True),text("后续保持原样。")])
fontcheck(cross,long_s,16)
fontcheck(cross,"后续保持原样",0)
assert pick(cross,"开头")[0]["size"]>25
# Force an image-only source through the real OCR pipeline. Never infer styles from confidence.
scan=pdf.open()
scanpage=scan.new_page(width=600,height=260)
line(scanpage,62,("Times-Bold","Channel Input"),size=22)
line(scanpage,110,"Observe the interval in each sample.",size=17)
png=scanpage.get_pixmap(matrix=pdf.Matrix(2,2)).tobytes("png")
sd=pdf.open()
sd.new_page(width=600,height=260).insert_image(scanpage.rect,stream=png)
sd.save(dst/"scan.pdf")
run("prepare",dst/"scan.pdf","--library",dst/"ocr","--ocr","1")
ob=next((dst/"ocr").iterdir())
op=load(ob/"work/pages/0001.json")
assert op["method"]=="ocr" and len(op["lines"])>=2 and not any("spans" in l for l in op["lines"])
assert "目读" in run("read",ob)
end=str(len(op['lines']))
to_file([["1.1","title","通道输入"],["1.2-"+end,"p","观察各样本的间隔。"]],ob/"work/zh/001.jsonl")
assert "目读" in run("check",ob)
assert "OCR" in str(ledger(ob)[1]["warnings"])
# Re-use a pre-update page ledger without spans, without ever writing to a paper archive.
notes=op["notes"]
op["notes"]=[]
save(ob/"work/pages/0001.json",op)
assert "目读" in run("read",ob)
op["method"]="native"
save(ob/"work/pages/0001.json",op)
assert "旧缓存" in run("read",ob)
assert not ledger(ob)[1]["errors"] and "缺少字形" in str(ledger(ob)[1]["warnings"])
op["method"]="ocr"
op["notes"]=notes
save(ob/"work/pages/0001.json",op)
save(dst/"audit.json",dict(fonts=fonts,invalid=len(bad),coverage=report["accounted"],
     pages=report["pdf_pages"],bookmarks=report["bookmarks"],warnings=report["warnings"],
     draft_sha256=digest(draft),ocr_lines=len(op["lines"])))
print("PASS synthetic checks",dst)
