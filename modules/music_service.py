#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
音乐服务

主链路: 局域网「小智曲库」(MyXiaoZhi_MediaServer, 默认 192.168.6.113:8100)
  GET /api/search?q=关键词 直接返回可播放的局域网 mp3 直链 (128k)
  → 不需要扫码登录、不需要网易云 cookie、不碰公网 CDN / FLAC
  → 依赖链: 8100 -> wy-lx-adapter:9527 -> netease-api:3000 (三者常驻, unless-stopped)
回退链路: music.use_media_server=False 或媒体服务不可达时, 走原 music.local_api_url
  (NeteaseCloudMusicApi), 保持原有行为不变。

内存约束(R1 512MB): 只缓存最近 20 条 rid->url 映射, 不做音频转发。
"""

import requests
import time
import random


class MusicService:
    """音乐服务类"""

    MEDIA_CACHE_MAX = 20

    def __init__(self, config):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36",
            "Referer": "https://music.163.com/"
        })
        self.cookie = None

        # 媒体服务专用会话: trust_env=False 不读 http_proxy, 保证内网直连
        self.media = requests.Session()
        self.media.trust_env = False
        self.media.headers.update({"Accept": "application/json"})

        # rid -> 歌曲信息(含 url), 供 /api/music/play 用 song_id 反查
        self._media_cache = {}
        self._media_order = []

    # ========== 局域网曲库(主链路) ==========

    def _get_media_url(self):
        return (self.config.get("music.media_url", "") or "").rstrip('/')

    def _media_enabled(self):
        return bool(self.config.get("music.use_media_server", True) and self._get_media_url())

    def _media_timeout(self):
        try:
            return float(self.config.get("music.media_timeout", 4))
        except (TypeError, ValueError):
            return 4.0

    def _cache_put(self, rid, song):
        rid = str(rid)
        if rid not in self._media_cache:
            self._media_order.append(rid)
        self._media_cache[rid] = song
        while len(self._media_order) > self.MEDIA_CACHE_MAX:
            self._media_cache.pop(self._media_order.pop(0), None)

    @staticmethod
    def _duration_to_sec(value):
        """8100 返回 '04:39', 旧前端契约是秒(int)"""
        if isinstance(value, (int, float)):
            return int(value)
        try:
            parts = str(value).split(':')
            return int(parts[0]) * 60 + int(parts[1]) if len(parts) == 2 else int(value)
        except (TypeError, ValueError):
            return 0

    def health(self):
        """Service Monitor 探活: () -> dict"""
        base = self._get_media_url()
        empty = {"ok": False, "url": base, "ver": None, "quality": None,
                 "sources": [], "lxDead": None}
        if not base:
            return dict(empty, error="未配置 music.media_url")
        try:
            resp = self.media.get(base + "/api/health", timeout=3)
            h = resp.json()
            dead = bool(h.get("lxDead"))
            return {
                "ok": bool(h.get("ok")) and not dead,
                "error": "lx adapter dead" if dead else "",
                "url": base,
                "ver": h.get("ver"),
                "quality": h.get("quality"),
                "sources": h.get("searchSources") or [],
                "lxDead": dead,
            }
        except Exception as e:
            return dict(empty, error=type(e).__name__ + ": " + str(e)[:120])

    def _media_search(self, keyword):
        """GET /api/search -> 统一成原有前端契约 {id,name,artist,album,duration,source,url}"""
        resp = self.media.get(
            self._get_media_url() + "/api/search",
            params={"q": keyword},
            timeout=self._media_timeout()
        )
        data = resp.json()
        songs = []
        for s in (data.get("list") or [])[:self.MEDIA_CACHE_MAX]:
            url = s.get("url") or ""
            if not url.startswith("http"):
                continue
            item = {
                "id": str(s.get("rid") or ""),
                "name": s.get("title") or "",
                "artist": s.get("artist") or "",
                "album": s.get("album") or "",
                "duration": self._duration_to_sec(s.get("duration")),
                "source": "mediaServer",
                "url": url,
            }
            songs.append(item)
            self._cache_put(item["id"], item)
        return songs

    # ========== 原有 API 地址(回退链路) ==========

    def _get_api_url(self):
        """获取API地址"""
        # 优先使用本地API
        local_url = self.config.get("music.local_api_url", "")
        if local_url:
            return local_url.rstrip('/')
        # 默认官方API
        return "https://netease-cloud-music-api-five-roan-25.vercel.app"

    def get_qrcode(self):
        """获取二维码 - 使用本地API"""
        api_url = self._get_api_url()

        try:
            response = self.session.get(
                f"{api_url}/login/qr/key",
                params={"timestamp": int(time.time())},
                timeout=10
            )
            data = response.json()

            if data.get("code") == 200:
                unikey = data.get("data", {}).get("unikey")
                qrurl = f"https://music.163.com/login?codekey={unikey}&type=1"
                return {"unikey": unikey, "qrurl": qrurl}
        except Exception as e:
            print(f"获取二维码失败: {e}")

        unikey = f"music_{int(time.time() * 1000)}{random.randint(1000, 9999)}"
        qrurl = f"https://music.163.com/login?codekey={unikey}&type=1"
        return {"unikey": unikey, "qrurl": qrurl}

    def check_qrcode_status(self, unikey):
        """检查二维码状态"""
        api_url = self._get_api_url()

        try:
            response = self.session.get(
                f"{api_url}/login/qr/check",
                params={"key": unikey, "timestamp": int(time.time())},
                timeout=10
            )
            data = response.json()

            code = data.get("code", -1)
            if code == 803:
                return "SUCCESS"
            elif code == 800:
                return "EXPIRED"
            elif code == 801:
                return "WAITING"
            elif code == 802:
                return "SCAN"
        except Exception as e:
            print(f"检查二维码状态失败: {e}")

        return "TIMEOUT"

    def login_with_cookie(self, cookie_str):
        """Cookie登录"""
        self.cookie = cookie_str
        for item in cookie_str.split(';'):
            if '=' in item:
                key, value = item.strip().split('=', 1)
                self.session.cookies.set(key, value)

        try:
            api_url = self._get_api_url()
            response = self.session.get(f"{api_url}/user/account", timeout=10)
            return response.json().get('code') == 200
        except Exception:
            return False

    def search(self, keyword, source="netEase"):
        """搜索音乐: 优先局域网曲库, 失败回退原网易云 API"""
        if self._media_enabled():
            try:
                songs = self._media_search(keyword)
                if songs:
                    return songs
            except Exception as e:
                print(f"曲库搜索失败, 回退网易云API: {e}")

        api_url = self._get_api_url()
        try:
            response = self.session.get(
                f"{api_url}/search",
                params={"keywords": keyword, "type": 1, "limit": 20},
                timeout=10
            )
            data = response.json()

            songs = []
            if data.get('result', {}).get('songs'):
                for song in data['result']['songs']:
                    artists = song.get('ar', [])
                    artist_name = ", ".join([a.get('name', '') for a in artists])
                    songs.append({
                        'id': song.get('id'),
                        'name': song.get('name'),
                        'artist': artist_name,
                        'album': song.get('ar', [{}])[0].get('name', '') if song.get('ar') else '',
                        'duration': song.get('dt', 0) // 1000,
                        'source': 'netEase'
                    })
            return songs
        except Exception as e:
            print(f"搜索失败: {e}")
            return []

    def get_play_url(self, song_id):
        """获取播放地址: 命中曲库缓存直接给局域网 mp3, 否则走原 /song/url"""
        if self._media_enabled():
            hit = self._media_cache.get(str(song_id))
            if hit and hit.get('url'):
                return {'url': hit['url'], 'br': 128000, 'size': 0,
                        'via': 'mediaServer', 'name': hit.get('name', ''),
                        'artist': hit.get('artist', '')}

        api_url = self._get_api_url()
        try:
            response = self.session.get(
                f"{api_url}/song/url",
                params={"id": song_id, "br": 320000},
                timeout=10
            )
            data = response.json()
            if data.get('data'):
                song_data = data['data'][0]
                return {
                    'url': song_data.get('url', ''),
                    'br': song_data.get('br', 0),
                    'size': song_data.get('size', 0),
                    'via': 'netEase'
                }
        except Exception as e:
            print(f"获取播放地址失败: {e}")
        return None

    def get_playlist(self, playlist_id):
        """获取歌单详情"""
        api_url = self._get_api_url()
        try:
            response = self.session.get(
                f"{api_url}/playlist/detail",
                params={"id": playlist_id},
                timeout=10
            )
            data = response.json()
            if data.get('playlist', {}).get('tracks'):
                tracks = data['playlist']['tracks']
                songs = []
                for song in tracks:
                    artists = song.get('ar', [])
                    artist_name = ", ".join([a.get('name', '') for a in artists])
                    songs.append({
                        'id': song.get('id'),
                        'name': song.get('name'),
                        'artist': artist_name,
                        'album': song.get('al', {}).get('name', ''),
                        'source': 'netEase'
                    })
                return songs
        except Exception as e:
            print(f"获取歌单失败: {e}")
        return []

    def get_favorite_list(self):
        """获取我喜欢歌单"""
        api_url = self._get_api_url()
        try:
            response = self.session.get(
                f"{api_url}/user/playlist",
                params={"uid": 0},
                timeout=10
            )
            data = response.json()
            if data.get('playlist'):
                for playlist in data['playlist']:
                    if playlist.get('name') == '我喜欢的音乐':
                        return self.get_playlist(playlist.get('id'))
        except Exception as e:
            print(f"获取喜欢歌单失败: {e}")
        return []
