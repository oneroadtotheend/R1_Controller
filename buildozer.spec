[app]

# 应用名称与包名
title = R1智能控制中心
package.name = controller
package.domain = com.r1controller

# 源码目录（项目根）
source.dir = .
source.exclude_dirs = .git,.github,ci,build,.buildozer,bin,__pycache__,.venv,venv
source.include_exts = py,png,jpg,kv,json,html,js,css,ttf,db,zip,txt
source.include_patterns = app/*,modules/*,config/*

# 版本号（对应 R1_controler_2.0.0）
version = 2.0.0

# 依赖（锁定纯Python版本，避免 pydantic v2 的 Rust 扩展在 p4a 无法编译）
# 不使用 kivy/SDL2：R1 定制 ROM 没有剪贴板服务，SDL2 bootstrap 启动时
# SDLClipboardHandler.addPrimaryClipChangedListener 会 NPE 崩溃。
# 注意：p4a 用 `pip download --no-deps` 装纯 Python 包，**不解析传递依赖**，
# 所以 fastapi/uvicorn/jinja2 的依赖必须全部显式列出，否则 APK 里 import 就报
# ModuleNotFoundError（第 10 版踩过 `No module named 'click'`）。
requirements = python3==3.11.9,hostpython3==3.11.9,pyjnius,fastapi==0.95.2,starlette==0.27.0,uvicorn==0.23.2,click==8.1.7,h11==0.14.0,anyio==3.7.1,sniffio==1.3.0,idna==3.6,typing_extensions==4.9.0,jinja2==3.1.2,markupsafe==2.1.5,pyyaml==6.0.1,requests==2.31.0,qrcode==7.4.2,pypng==0.20220715.0,pillow==10.1.0,pydantic==1.10.13

# 横竖屏都支持
orientation = portrait
fullscreen = True

# 入口 / bootstrap
# R1 定制 ROM 既缺剪贴板服务(SDL2 bootstrap 启动 NPE)，
# 又没有任何 WebView 实现包 com.android.webview(webview bootstrap 启动抛
# AndroidRuntimeException)。因此改用 service_only bootstrap：
# 它只有一个 org.kivy.android.PythonActivity(无 SDL2 / 无 WebView)，
# 直接启动 Python 线程跑 main.py，控制端页面由局域网浏览器访问。
# Manifest 固定 PythonActivity，不需要 android.entrypoint。
p4a.bootstrap = service_only
# R1 原厂 com.phicomm.speaker.device 已占用 8080，改用 8081 避免冲突。
# 端口在 config/config_manager.py 的 server.port 配置。

# 权限：联网加载Web资源/外部CDN、录音(语音)、唤醒锁(防休眠)
android.permissions = INTERNET,ACCESS_NETWORK_STATE,RECORD_AUDIO,WAKE_LOCK,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE

# Android API 级别（R1 为老设备，min 21 兼容）
android.targetapi = 31
android.minapi = 21
android.accept_sdk_license = True
android.wakelock = True

# 架构：R1 (RK3229) 为 ARMv7 32位
android.archs = armeabi-v7a

# 允许明文(http)流量：WebView 需要加载本地 http://127.0.0.1 的 FastAPI 服务
android.allow_cleartext_traffic = True
android.private_storage = True

# p4a 用 master 分支(stable 没有 --only-binary=:all: 限制,会直接装失败)
p4a.branch = master

log_level = 2
build_type = debug

[buildozer]
log_level = 2
warn_on_root = 0
build_dir = ./build
bin_dir = ./bin
