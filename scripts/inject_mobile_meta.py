# -*- coding: utf-8 -*-
"""给 Streamlit 的 index.html 注入 iOS「添加到主屏幕」所需的元信息。

iOS 只有读到 apple-mobile-web-app-capable 才会以全屏方式打开主屏幕图标，
否则仍会带上 Safari 地址栏。Docker 构建时执行一次即可。
"""
import os

import streamlit

MARKER = "lili-mobile-meta"

SNIPPET = """    <!-- lili-mobile-meta -->
    <meta name="apple-mobile-web-app-capable" content="yes" />
    <meta name="mobile-web-app-capable" content="yes" />
    <meta name="apple-mobile-web-app-status-bar-style" content="default" />
    <meta name="apple-mobile-web-app-title" content="理理" />
    <meta name="theme-color" content="#2F6F63" />
    <link rel="apple-touch-icon" href="/app/static/apple-touch-icon.png" />
    <link rel="icon" type="image/png" href="/app/static/icon-192.png" />
    <link rel="manifest" href="/app/static/manifest.json" />
"""


def main() -> int:
    path = os.path.join(os.path.dirname(streamlit.__file__), "static", "index.html")
    html = open(path, encoding="utf-8").read()
    if MARKER in html:
        print("already patched:", path)
        return 0
    html = html.replace("</head>", SNIPPET + "  </head>", 1)
    open(path, "w", encoding="utf-8").write(html)
    print("patched:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
