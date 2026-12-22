#!/usr/bin/env python3
"""一条命令发布：扫描 articles/ → 内联进 index.html → 提交 → 推送。

用法：
    python3 tools/publish.py                # 提交说明自动用时间
    python3 tools/publish.py "加了新文章"    # 自定义提交说明
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd, capture=False):
    r = subprocess.run(cmd, cwd=ROOT, text=True,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if r.returncode != 0:
        if capture and r.stdout:
            print(r.stdout.strip(), file=sys.stderr)
        print(f"失败：{' '.join(cmd)}", file=sys.stderr)
        raise SystemExit(r.returncode)
    return (r.stdout or "").strip()


def main() -> int:
    run([sys.executable, "tools/build-inline.py"])

    run(["git", "add", "-A"])
    if not run(["git", "status", "--porcelain"], capture=True):
        print("没有需要提交的改动，跳过提交与推送。")
        return 0

    msg = " ".join(sys.argv[1:]).strip() or time.strftime("post: %Y-%m-%d %H:%M")
    run(["git", "commit", "-m", msg])
    run(["git", "push", "origin", "HEAD"])
    print("已推送，GitHub Pages 会自动重建。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())