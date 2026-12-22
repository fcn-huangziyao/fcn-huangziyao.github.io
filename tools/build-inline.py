#!/usr/bin/env python3
"""把 articles/*.md 全部写进 index.html 的 INLINE 区。

不需要清单文件，扫目录即可。排序规则：date 倒序，同日期按文件名升序。
新增或修改文章后跑一次，页面就更新了。

用法：python3 tools/build-inline.py
"""
import base64
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "index.html"
ARTICLES = ROOT / "articles"

START = "<!-- INLINE:START -->"
END = "<!-- INLINE:END -->"

FM = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n", re.S)


def meta_of(text: str) -> dict:
    m = FM.match(text)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def main() -> int:
    files = sorted(p for p in ARTICLES.glob("*.md") if p.is_file())
    if not files:
        print("articles/ 下没有 .md 文件", file=sys.stderr)
        return 1

    items = []
    for path in files:
        raw = path.read_text(encoding="utf-8")
        meta = meta_of(raw)
        items.append({
            "file": path.name,
            "date": meta.get("date", ""),
            "b64": base64.b64encode(raw.encode("utf-8")).decode("ascii"),
        })

    items.sort(key=lambda a: a["file"])
    items.sort(key=lambda a: a["date"], reverse=True)

    payload = json.dumps(items, ensure_ascii=False)
    payload = payload.replace("</script>", "<\\/script>")

    html = HTML.read_text(encoding="utf-8")
    block = (
        f'{START}\n<script type="application/json" id="siteArticles">{payload}</script>\n{END}'
    )
    new_html, count = re.subn(
        re.escape(START) + r".*?" + re.escape(END), block, html, flags=re.S
    )
    if count != 1:
        print("index.html 中找不到 INLINE 标记", file=sys.stderr)
        return 1

    HTML.write_text(new_html, encoding="utf-8")
    print(f"已内联 {len(items)} 篇：")
    for a in items:
        print(f"  {a['date'] or '(无日期)'}  {a['file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())