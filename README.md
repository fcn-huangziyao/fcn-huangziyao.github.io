# 狗屎 · 文章站

一个单文件文章站：首屏只有大字名字「狗屎」，下面是文章列表，点进去是阅读页（含目录、阅读进度、代码高亮、水印）。除名字之外不放任何个人信息。

线上地址：<https://fcn-huangziyao.github.io/>

## 目录结构

```
index.html              页面全部内容：样式、脚本、内联文章数据都在这里
articles/*.md           文章原文
articles/manifest.json  文章清单，决定收录哪些文件以及同日期文章的先后
tools/build-inline.py   把 articles/ 的内容写进 index.html 的 INLINE 区
.nojekyll               关闭 GitHub Pages 的 Jekyll 处理，让 .md 按原文提供
```

## 本地预览

```bash
cd ~/Projects/personal_page
python3 -m http.server 8000
```

打开 <http://localhost:8000>。不要直接双击 `index.html`：`file://` 下浏览器的 `fetch` 会被拦，页面只能显示 index.html 里内联的那份副本。

## 加一篇文章

1. 在 `articles/` 下新建 Markdown，文件名就是 URL，例如 `my-post.md`；
2. 在 `articles/manifest.json` 的 `articles` 数组里追加一项（**数组顺序决定同日期文章的先后**）：

   ```json
   { "file": "my-post.md", "date": "2026-12-22" }
   ```

3. 重新生成内联数据：

   ```bash
   python3 tools/build-inline.py
   ```

4. 提交并推送。

第 3 步别省。页面渲染文章列表时**先用 index.html 里的内联数据**，再在 900ms 后尝试 `fetch` 网络上的 md 做刷新；在豆包预览、单文件分发这类 `fetch` 不可用的环境里，没跑脚本新文章就不会出现。GitHub Pages 上有网络，能兜住，但不建议依赖。

## 排序

`date` 倒序；日期相同则按 `manifest.json` 里的数组顺序。所以「（一）」要排在「（二）」前面，就把（一）写在数组前面。文章页底部的上一篇/下一篇也按这个顺序走。

## 文章头部的元信息（可选）

```markdown
---
title: 标题
date: 2026-12-22
summary: 列表里显示的摘要
tags: 标签一, 标签二
---
```

- 没有 `title` 就取正文第一个 `# 标题`；正文里的这个 H1 不会重复渲染；
- 没有 `summary` 就取正文第一段；
- `date` 同时写在清单和头部时，以清单为准。

## 水印

阅读页正文区覆盖着一层斜向重复的「狗屎」，文字取自 `index.html` 里的 `SITE.name`，由 `buildWatermark()` 生成；亮色主题下自动转成浅黑，打印时保留。

改名字要同时改：`SITE.name`、`<title>`、顶栏的品牌字、首屏 `.hero-name`、页脚 `.fname`。

## 亮色 / 暗色

右上角按钮切换，选择存在 localStorage（key `goushi-theme`），默认暗色。亮色是 `#f7f5ef` 暖白底，变量和局部覆盖都在 `index.html` 的「亮色主题」注释块里。

## 发布

```bash
git add .
git commit -m "update"
git push
```

`main` 分支推送后 GitHub Pages 自动重建，约半分钟生效。仓库必须保留 `.nojekyll`，否则 Jekyll 会处理 `articles/*.md`。

## 依赖

- marked 12.0.2（Markdown 渲染）、highlight.js 11.9.0（代码高亮），走 jsDelivr CDN；
- 字体走 `miaoda.feishu.cn` 镜像，加载失败回退系统字体。