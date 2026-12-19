#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
斐讯R1智能控制中心 - Web版
部署在斐讯R1设备上，通过浏览器访问管理

两种运行模式：
  - PC模式：直接 uvicorn 运行，浏览器访问
  - Android模式(打包为APK)：p4a service_only bootstrap 后台运行本地FastAPI服务
"""

import os


def _install_android_ssl_stub():
    """R1(Android 5.1.1) 专用：注入一个仅满足 http 场景的 ssl 桩模块。

    p4a 编出的 _ssl.cpython-311.so 依赖 OpenSSL 3.x 的 libcrypto.so，
    但 Android 5.1 的 linker 会优先命中 /system/lib/libcrypto.so
    (旧 BoringSSL)，导致 `import ssl` 报
    `cannot locate symbol "X509_OBJECT_free"`。控制端与局域网曲库都走
    http://，不需要 TLS；uvicorn 只在模块导入时读取几个 ssl 常量，
    所以注入桩即可，HTTPS 相关函数一旦被调用会明确报错。
    """
    if not os.environ.get('ANDROID_ARGUMENT'):
        return
    import sys
    import types
    if 'ssl' in sys.modules:
        return
    m = types.ModuleType('ssl')
    m.PROTOCOL_TLS = 2
    m.PROTOCOL_TLS_CLIENT = 16
    m.PROTOCOL_TLS_SERVER = 16
    m.CERT_NONE = 0
    m.CERT_OPTIONAL = 1
    m.CERT_REQUIRED = 2
    m.SSLContext = object
    m.VerifyMode = int
    m.SSLError = OSError
    m.SSLWantReadError = OSError
    m.SSLWantWriteError = OSError
    m.SSLEOFError = OSError
    m.SSLCertVerificationError = OSError
    m.SSLSyscallError = OSError
    m.SSLZeroReturnError = OSError
    m.SSLError = OSError
    m.CertificateError = OSError
    m.HAS_SNI = False
    m.HAS_ALPN = False
    m.OPENSSL_VERSION_NUMBER = 0
    m.OPENSSL_VERSION_INFO = (0, 0, 0, 0, 0)
    m.OPENSSL_VERSION = 'unavailable (R1 Android 5.1 compatibility stub)'
    for _name in ('OP_ALL', 'OP_NO_SSLv2', 'OP_NO_SSLv3', 'OP_NO_TLSv1',
                  'OP_NO_TLSv1_1', 'OP_NO_TLSv1_2', 'OP_NO_TLSv1_3',
                  'OP_NO_COMPRESSION', 'OP_CIPHER_SERVER_PREFERENCE',
                  'OP_SINGLE_DH_USE', 'OP_SINGLE_ECDH_USE'):
        setattr(m, _name, 0)
    class _DummyContext(object):
        """urllib.request.build_opener() 会构造 HTTPSHandler 并预建 context，
        必须给个能实例化的对象，真正发起 https 时再明确报错。"""
        post_handshake_auth = None

        def set_alpn_protocols(self, *args, **kwargs):
            pass

        def wrap_socket(self, *args, **kwargs):
            raise NotImplementedError('TLS is unavailable on this R1 build; use http:// only')

    m.create_default_context = lambda *a, **k: _DummyContext()
    m._create_unverified_context = lambda *a, **k: _DummyContext()
    m._create_default_https_context = lambda *a, **k: _DummyContext()
    m.wrap_socket = lambda *a, **k: _DummyContext().wrap_socket()
    sys.modules['ssl'] = m


_install_android_ssl_stub()

import uvicorn
from app import create_app
from config.config_manager import ConfigManager


def _build_app():
    config = ConfigManager()
    config.load()
    app = create_app(config)
    return config, app


def run_pc():
    """PC模式：直接运行Web服务"""
    config, app = _build_app()
    host = config.get("server.host", "0.0.0.0")
    port = config.get("server.port", 8080)
    print(f"🚀 斐讯R1智能控制中心 启动中...")
    print(f"📱 请在浏览器访问: http://{host if host != '0.0.0.0' else 'localhost'}:{port}")
    # R1资源有限，不启用reload
    uvicorn.run(app, host=host, port=port, reload=False)


def run_android():
    """Android模式(APK)：p4a service_only bootstrap 后台运行本地FastAPI

    service_only bootstrap 的 PythonActivity 无 SDL2 / 无 WebView（R1 定制 ROM
    既缺剪贴板服务又缺 com.android.webview），直接启动 Python 线程跑 main.py。
    因此这里阻塞式运行 uvicorn 即可，控制端页面由局域网浏览器访问控制。
    """
    config, app = _build_app()
    port = config.get("server.port", 8081)
    # 监听所有网卡，便于局域网其它设备直接访问控制端
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    # python-for-android 在APK运行时会设置 ANDROID_ARGUMENT 环境变量
    if os.environ.get('ANDROID_ARGUMENT'):
        run_android()
    else:
        run_pc()
