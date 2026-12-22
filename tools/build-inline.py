#!/usr/bin/env python3
"""把 articles/ 下的 Markdown 内联进 index.html 的 INLINE 区。

页面渲染时优先用这份内联数据（离线、单文件、发布预览都靠它），
900ms 后才尝试 fetch 网络上的 md 做刷新。所以新增或修改文章、
改完 manifest.json 之后都要跑一次，否则预览里看不到变化。

清单数组顺序即同日期文章的显示顺序。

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
MANIFEST = ARTICLES / "manifest.json"

START = "<!-- INLINE:START -->"
END = "<!-- INLINE:END -->"


def main() -> int:
    if not MANIFEST.exists():
        print("缺少 articles/manifest.json", file=sys.stderr)
        return 1

    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if isinstance(entries, dict):
        entries = entries.get("articles", [])

    items = []
    for entry in entries:
        file = entry if isinstance(entry, str) else entry.get("file")
        if not file:
            continue
        path = ARTICLES / file
        if not path.exists():
            print(f"跳过不存在的文件：{file}", file=sys.stderr)
            continue
        body = path.read_text(encoding="utf-8").encode("utf-8")
        items.append({
            "file": file,
            "date": entry.get("date", "") if isinstance(entry, dict) else "",
            "b64": base64.b64encode(body).decode("ascii"),
        })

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
    print(f"已内联 {len(items)} 篇文章 -> index.html ({len(payload)} 字节)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())