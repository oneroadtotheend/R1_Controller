#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
极简 requests 兼容层（供 APK 内运行使用）

R1 的 Android 5.1.1 有两个环境限制：
  1. p4a 打出的 _ssl.so 会被系统 /system/lib/libcrypto.so(BoringSSL) 抢先
     解析，缺 X509_OBJECT_free 等 OpenSSL 3.x 符号，import ssl 必失败；
  2. p4a 的 requirements 只装纯 Python 包时不会带上
     urllib3 / idna / certifi / charset_normalizer，requests 无法使用。

本模块用标准库 urllib.request 实现项目实际用到的 requests 子集，
只走 http:// 明文（控制端与局域网曲库都是 http），不 import ssl。
"""

import json
import urllib.error
import urllib.parse
import urllib.request


class RequestException(Exception):
    pass


class Timeout(RequestException):
    pass


class ConnectionError(RequestException):
    pass


class HTTPError(RequestException):
    pass


class _Exceptions:
    RequestException = RequestException
    Timeout = Timeout
    ConnectionError = ConnectionError
    HTTPError = HTTPError


exceptions = _Exceptions()


class Response:
    def __init__(self, status_code, content, url):
        self.status_code = status_code
        self.content = content
        self.url = url
        self.encoding = "utf-8"

    @property
    def text(self):
        return self.content.decode(self.encoding, "replace")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError("HTTP %s for %s" % (self.status_code, self.url))


class Session:
    def __init__(self):
        self.headers = {}
        # 与 requests 同名：False 时不读 http_proxy / HTTPS_PROXY 环境变量
        self.trust_env = True

    def request(self, method, url, **kwargs):
        params = kwargs.get("params")
        if params:
            sep = "&" if "?" in url else "?"
            url = url + sep + urllib.parse.urlencode(params)

        headers = dict(self.headers)
        headers.update(kwargs.get("headers") or {})

        data = kwargs.get("data")
        if kwargs.get("json") is not None:
            data = json.dumps(kwargs["json"]).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        if isinstance(data, str):
            data = data.encode("utf-8")
        elif isinstance(data, (dict, list)):
            data = urllib.parse.urlencode(data).encode("utf-8")
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

        timeout = kwargs.get("timeout", 10)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)

        if self.trust_env:
            opener = urllib.request.build_opener()
        else:
            # 空代理表：内网直连，绕开环境变量里的代理
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout) as r:
                return Response(r.status, r.read(), url)
        except urllib.error.HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b""
            return Response(e.code, body, url)
        except Exception as e:
            msg = str(e)
            if "timed out" in msg.lower() or "timeout" in msg.lower():
                raise Timeout(msg)
            raise ConnectionError(msg)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def put(self, url, **kwargs):
        return self.request("PUT", url, **kwargs)

    def delete(self, url, **kwargs):
        return self.request("DELETE", url, **kwargs)


_default = Session()


def request(method, url, **kwargs):
    return _default.request(method, url, **kwargs)


def get(url, **kwargs):
    return _default.get(url, **kwargs)


def post(url, **kwargs):
    return _default.post(url, **kwargs)


def put(url, **kwargs):
    return _default.put(url, **kwargs)


def delete(url, **kwargs):
    return _default.delete(url, **kwargs)
