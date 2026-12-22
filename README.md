# fcn-huangziyao.github.io

文章站。只有文章和「狗屎」这个名字。

- `index.html` — 全部页面、样式与脚本（单文件）
- `articles/` — 文章 Markdown
- `articles/manifest.json` — 文章清单（决定列表与排序）
- `tools/build-inline.py` — 把文章内联进 HTML，供单文件预览兜底
- `.nojekyll` — 关闭 GitHub Pages 的 Jekyll 处理，让 `.md` 按原样提供

## 本地预览

页面用 `fetch` 读取 Markdown，直接双击打开 `index.html` 会被浏览器的 `file://` 策略拦住（此时会用内联的副本兜底，但新增文章不会同步）。正常预览用本地服务：

```bash
cd ~/Projects/personal_page
python3 -m http.server 8000
```

打开 <http://localhost:8000>。

## 发布

仓库是 `fcn-huangziyao/fcn-huangziyao.github.io`，默认分支 `main`，GitHub Pages 从根目录发布：

```bash
git add .
git commit -m "update"
git push
```

推送后 Pages 自动重建，地址是 <https://fcn-huangziyao.github.io/>。

> 注意：页面根目录必须保留 `.nojekyll`，否则 GitHub Pages 会用 Jekyll 处理 Markdown，`articles/*.md` 会被改写、`fetch` 取不到原文。

## 加一篇新文章

1. 在 `articles/` 新建 `.md`，文件名即地址，例如 `my-post.md`；
2. 在 `articles/manifest.json` 的 `articles` 数组里加一条：

   ```json
   { "file": "my-post.md", "date": "2026-12-22" }
   ```

3. 提交推送。

文章开头可选写元信息：

```markdown
---
title: 标题
date: 2026-12-22
summary: 列表里显示的摘要
tags: 标签一, 标签二
---
```

不写 `title` 会取正文第一个 `# 标题`；不写 `summary` 会取正文第一段。正文开头的 H1 不会重复渲染（标题已经显示在文章头部）。

## 水印

阅读页正文区域的水印由 `index.html` 里的 `buildWatermark()` 生成，文字取自 `SITE.name`。改名字要同时改 `SITE.name` 和页面中硬编码的几处「狗屎」（导航、页脚、`<title>`、`hero-name`）。

## 单文件预览

`index.html` 里有一段 `INLINE` 区域，保存了所有文章的副本，用于直接打开文件或发布成单文件时兜底。新增文章后想让单文件版本也带上新文章：

```bash
python3 tools/build-inline.py
```

线上是实时 `fetch`，不跑这个脚本不影响内容。

## 依赖

- marked 12（Markdown 渲染）、highlight.js 11（代码高亮），走 jsDelivr CDN；
- 字体走 `miaoda.feishu.cn` 镜像，加载失败自动回退系统字体。