# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [
    ("app.py", "."),
    ("core", "core"),
    ("exporters", "exporters"),
]
binaries = []
hiddenimports = [
    "streamlit",
    "sqlite3",
    "docx",
    "pypdf",
    "PIL",
    "requests",
    "pptx",
    "reportlab",
    "pykakasi",
    "youtube_transcript_api",
    "edge_tts",
    "gtts",
    "anthropic",
    "openai",
    "google.genai",
    "googleapiclient",
    "google.oauth2",
    "google_auth_oauthlib",
]

for pkg in ("streamlit", "pykakasi", "reportlab", "docx", "pptx", "anthropic", "openai", "google.genai"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="LessonStudioV2",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="app_icon.ico",
)
