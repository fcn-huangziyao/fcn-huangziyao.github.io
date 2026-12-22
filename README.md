# fcn-huangziyao.github.io

个人文章站，线上地址 <https://fcn-huangziyao.github.io/>。

```
index.html              页面结构、样式、脚本，以及内联的文章数据
articles/*.md           文章
articles/manifest.json  文章清单
tools/build-inline.py   把 articles/ 写入 index.html
.nojekyll               关闭 GitHub Pages 的 Jekyll
```

## 加文章

1. 在 `articles/` 新建 `.md`，文件名即文章地址；
2. 在 `articles/manifest.json` 的数组里追加 `{ "file": "文件名.md", "date": "2026-12-22" }`，数组顺序即同日期文章的先后；
3. 执行 `python3 tools/build-inline.py`；
4. `git push`。

页面先用 index.html 里的内联数据渲染，所以第 3 步不能省。

文章开头可以写：

```markdown
---
title: 标题
date: 2026-12-22
summary: 摘要
tags: 标签一, 标签二
---
```

不写 `title` 取正文第一个 `# 标题`，不写 `summary` 取第一段。

## 本地预览

```bash
python3 -m http.server 8000
```

打开 <http://localhost:8000>，不要直接用 `file://` 打开。

## 依赖

marked 12.0.2、highlight.js 11.9.0（jsDelivr），字体走 miaoda.feishu.cn 镜像。