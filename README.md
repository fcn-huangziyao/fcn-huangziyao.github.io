# fcn-huangziyao.github.io

个人文章站，线上地址 <https://fcn-huangziyao.github.io/>。

```
index.html            页面结构、样式、脚本，以及内联的文章数据
articles/*.md         文章
tools/build-inline.py 扫 articles/ 写入 index.html
tools/publish.py      内联 + 提交 + 推送，一条命令
.nojekyll             关闭 GitHub Pages 的 Jekyll
```

## 加文章

1. 在 `articles/` 新建 `.md`，文件名即文章地址；
2. 运行 `python3 tools/publish.py`。

没有清单文件要改，脚本会扫描目录。排序是 date 倒序，同日期按文件名升序，所以 `foo-1.md` 会排在 `foo-2.md` 前面。

文章开头建议写日期，不写就排到最后：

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

打开 <http://localhost:8000>，不要直接用 `file://` 打开。改完文章想先看效果，跑 `python3 tools/build-inline.py` 后刷新即可，这一步不推送。

## 依赖

marked 12.0.2、highlight.js 11.9.0（jsDelivr），字体走 miaoda.feishu.cn 镜像。