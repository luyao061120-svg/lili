# -*- coding: utf-8 -*-
"""把桌面版打包成 dist/Lili/Lili.exe（Windows）。

用法：
    python build_desktop.py
"""
import PyInstaller.__main__

# 这些包不是本项目依赖，排除后可显著缩短打包时间、减小体积。
EXCLUDES = [
    "torch", "torchvision", "torchaudio", "transformers", "tensorflow",
    "matplotlib", "scipy", "pygame", "sklearn", "numba", "cv2",
    "IPython", "notebook", "jupyter", "pytest", "tkinter",
]

args = [
    "desktop.py",
    "--name", "Lili",
    "--onedir",
    "--windowed",
    "--noconfirm",
    "--clean",
    "--icon", "static/icon.ico",
    "--add-data", "app.py;app",
    "--add-data", "data/emotion_seed.json;app/data",
    "--collect-all", "streamlit",
    "--collect-all", "altair",
    "--collect-all", "extra_streamlit_components",
    "--collect-all", "webview",
    "--collect-submodules", "agent",
]
for name in EXCLUDES:
    args.extend(["--exclude-module", name])

PyInstaller.__main__.run(args)
