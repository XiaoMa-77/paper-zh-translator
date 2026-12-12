"""渲染后端：优先用本机 Chromium 内核的 --headless 打印，找不到再退回 Playwright。

之所以不用 WeasyPrint：它做不出跨栏浮动与实测高度分页，输出会退化成单栏。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def find_browser() -> str:
    env = os.environ.get("PAPERTRANS_BROWSER")
    if env and os.path.exists(env):
        return env
    for p in CANDIDATES:
        if os.path.exists(p):
            return p
    for name in ("msedge", "chrome", "chromium", "chromium-browser", "google-chrome"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError(
        "找不到 Chromium 内核浏览器。请设置 PAPERTRANS_BROWSER 指向 msedge/chrome 可执行文件。"
    )


def _run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="ignore", timeout=timeout)


def _playwright(url: str, timeout: int, output: Path | None) -> str:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise RuntimeError("请配置 PAPERTRANS_BROWSER 或安装 Playwright 和 Chromium") from exc
    try:
        with sync_playwright() as driver:
            # Edge on Windows can exit successfully without writing --dump-dom.
            # Its Playwright channel works without a second browser installation.
            channel = "msedge" if any(Path(p).is_file() for p in CANDIDATES if p.endswith("msedge.exe")) else None
            browser = driver.chromium.launch(channel=channel, headless=True, timeout=timeout * 1000)
            try:
                page = browser.new_page()
                page.set_default_timeout(timeout * 1000)
                page.goto(url, wait_until="load")
                if output is not None:
                    page.pdf(path=str(output), prefer_css_page_size=True, print_background=True)
                    return ""
                return page.content()
            finally:
                browser.close()
    except Error as exc:
        raise RuntimeError(f"Playwright 渲染失败：{exc}") from exc


def _render(html_path: str, timeout: int, output: Path | None = None) -> str:
    url = Path(html_path).resolve().as_uri()
    try:
        args = [find_browser(), "--headless=new", "--disable-gpu"]
        if output is None:
            args += ["--virtual-time-budget=10000", "--dump-dom"]
        else:
            args += ["--no-pdf-header-footer", f"--print-to-pdf={output}"]
        result = _run([*args, url], timeout=timeout)
        if output is None and result.stdout.strip():
            return result.stdout
        if output is not None and output.is_file() and output.stat().st_size:
            return ""
        raise RuntimeError(f"浏览器没有生成输出（退出码 {result.returncode}）{result.stderr[:400]}")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        if os.environ.get("PAPERTRANS_BROWSER"):
            raise RuntimeError(str(exc)) from exc
        try:
            return _playwright(url, timeout, output)
        except RuntimeError as fallback:
            raise RuntimeError(f"{exc}；备用渲染失败：{fallback}") from fallback


def print_pdf(html_path: str, pdf_path: str, timeout: int = 180) -> str:
    target = Path(pdf_path).absolute()
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        temporary = Path(directory) / "print.pdf"
        _render(html_path, timeout, temporary)
        with temporary.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise RuntimeError("打印失败：输出不是 PDF")
        temporary.replace(target)
    return pdf_path


def dump_dom(html_path: str, timeout: int = 120) -> str:
    return _render(html_path, timeout)


def is_full_width(block_html: str) -> bool:
    return re.search(r'class="[^"]*\b(?:full|head)\b', block_html[:160]) is not None


def measure_blocks(blocks: list[str], css: str, workdir: str,
                   span_width: str = "514pt", col_width: str = "250.5pt") -> list[float]:
    """在浏览器里真实排一遍，取每个块的高度（pt）。这是全流程精度的地基。"""
    parts = [f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head><body>']
    for i, b in enumerate(blocks):
        w = span_width if is_full_width(b) else col_width
        parts.append(f'<div id="m{i}" style="width:{w};"><div>{b}</div></div>')
    parts.append(
        f'<pre id="out"></pre><script>window.addEventListener("load",function(){{'
        f'var r=[];for(var i=0;i<{len(blocks)};i++){{var el=document.getElementById("m"+i).firstElementChild;'
        f'var cs=getComputedStyle(el);r.push([i,el.getBoundingClientRect().height+parseFloat(cs.marginTop)+parseFloat(cs.marginBottom)]);}}'
        f'document.getElementById("out").textContent=JSON.stringify(r);}});</script></body></html>'
    )
    tmp = os.path.join(workdir, "_measure.html")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    dom = dump_dom(tmp)
    m = re.search(r'<pre id="out">(.*?)</pre>', dom, re.DOTALL)
    if not m:
        raise RuntimeError("测高失败：浏览器未返回测量结果")
    import json
    data = json.loads(m.group(1))
    return [h * 0.75 for _, h in data]      # 屏幕 px → 打印 pt
