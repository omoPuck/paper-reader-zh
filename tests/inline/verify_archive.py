"""SPDX-License-Identifier: AGPL-3.0-only
Publish the reviewed synthetic draft locally, then check idempotence and hashes.
"""
from pathlib import Path
import json, hashlib, subprocess, sys

root=Path(sys.argv[1]).resolve()
dst=Path(sys.argv[2]).resolve()
review=sys.argv[3]
assert review.strip()
book=next((dst/"lib").glob("input-*"))
proof=book/"work/proof"
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    return json.loads(p.read_text("utf8"))
audit=load(dst/"audit.json")
assert digest(proof/"draft.pdf")==audit["draft_sha256"]
for _ in range(2):
    subprocess.run([sys.executable,"-B","-X","utf8",str(root/"scripts/paper.py"),
                    "publish",str(book),"--review",review],check=True)
assert len(list(book.glob("中文阅读版*.pdf")))==len(list(book.glob("归档*.json")))==1
manifest=load(book/"归档.json")
assert digest(book/manifest["file"])==manifest["pdf_sha256"]==audit["draft_sha256"]
assert digest(book/"原文.pdf")==manifest["source"]["sha256"]==digest(dst/"input.pdf")
assert manifest["stamp"]==load(proof/"review.json")["stamp"]
assert not manifest["errors"]
print("PASS archive",manifest["pdf_sha256"])
