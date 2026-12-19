/*
 * R1_Controller - WebView 音频播放器 (ES5, 兼容 Android 5.1 System WebView)
 *
 * 音频流: <audio> 直接拉曲库返回的局域网 128k mp3，不经过 Python、不占 512MB 内存。
 * 用法: 页面引入 <script src="/static/music_player.js"></script>，然后
 *   R1Music.playList(searchResults, 0);   // [{id,name,artist,url}, ...]
 *   R1Music.playUrl(url, title, artist);
 *   R1Music.playByKeyword('海阔天空', cb); // 供语音模块调用
 *   R1Music.toggle() / next() / prev() / stop() / setVolume(0.8)
 *   R1Music.onChange(function(state){ ... });
 *
 * 不用 fetch / Promise / async / 箭头函数 / 模板字符串，
 * 因为 R1 是 Android 5.1 的老 WebView。
 */
(function (global) {
  'use strict';

  var audio = null;
  var tip = null;
  var list = [];
  var cur = -1;
  var failN = 0;
  var callbacks = [];

  function el(tag, id, text) {
    var e = document.createElement(tag);
    if (id) { e.id = id; }
    if (text !== undefined) { e.appendChild(document.createTextNode(text)); }
    return e;
  }

  function mount() {
    if (audio) { return; }
    if (!document.getElementById('r1music-style')) {
      var st = document.createElement('style');
      st.id = 'r1music-style';
      st.appendChild(document.createTextNode(
        '#r1music-tip{position:fixed;left:12px;right:12px;bottom:12px;z-index:99999;' +
        'background:rgba(24,28,36,.94);color:#ffb4a8;padding:8px 12px;border-radius:6px;' +
        'font:13px sans-serif;display:none}'
      ));
      document.head.appendChild(st);
    }
    tip = el('div', 'r1music-tip', '');
    document.body.appendChild(tip);
    audio = document.createElement('audio');
    audio.setAttribute('preload', 'metadata');
    audio.style.display = 'none';
    document.body.appendChild(audio);

    audio.addEventListener('play', emit);
    audio.addEventListener('pause', emit);
    audio.addEventListener('ended', function () { api.next(); });
    audio.addEventListener('error', function () {
      failN++;
      note('音频加载失败，正在尝试下一首…');
      if (failN <= 2 && list.length > 1) { api.next(); }
      else { note('音频加载失败：请检查曲库服务 192.168.6.113:8100'); }
    });
  }

  function note(msg) {
    if (!tip) { return; }
    tip.innerHTML = '';
    tip.appendChild(document.createTextNode(msg || ''));
    tip.style.display = msg ? 'block' : 'none';
    if (msg && msg.indexOf('失败') >= 0) {
      global.setTimeout(function () {
        if (tip && tip.style.display !== 'none') { note(''); }
      }, 6000);
    }
  }

  function state() {
    return {
      playing: audio ? !audio.paused : false,
      index: cur,
      song: list[cur] || null,
      total: list.length,
      position: audio ? audio.currentTime : 0,
      duration: audio ? audio.duration : 0
    };
  }

  function emit() {
    var s = state();
    for (var i = 0; i < callbacks.length; i++) {
      try { callbacks[i](s); } catch (e) {}
    }
  }

  function valid(s) { return s && typeof s.url === 'string' && s.url.indexOf('http') === 0; }

  function xhr(method, path, body, cb) {
    var x = new XMLHttpRequest();
    x.open(method, path, true);
    x.timeout = 9000;
    x.setRequestHeader('Content-Type', 'application/json');
    x.onreadystatechange = function () {
      if (x.readyState !== 4) { return; }
      var d = null;
      try { d = JSON.parse(x.responseText); } catch (e) { d = null; }
      cb(x.status === 200 && d ? d : { results: [], error: 'http_' + x.status });
    };
    x.ontimeout = function () { cb({ results: [], error: 'timeout' }); };
    x.onerror = function () { cb({ results: [], error: 'network_error' }); };
    x.send(body ? JSON.stringify(body) : null);
  }

  function playAt(i) {
    mount();
    if (i < 0 || i >= list.length) { return false; }
    cur = i;
    failN = 0;
    note('');
    audio.src = list[i].url;
    var p = audio.play();
    if (p && p.catch) {
      p.catch(function () { note('自动播放受限，请点一下播放按钮'); });
    }
    emit();
    return true;
  }

  var api = {
    /* 直接给一批搜索结果（曲库的 results 已自带局域网 mp3 url） */
    playList: function (items, index) {
      list = [];
      for (var i = 0; i < (items || []).length; i++) {
        if (valid(items[i])) { list.push(items[i]); }
      }
      if (!list.length) { note('没有可播放的音频地址'); return false; }
      return playAt(index || 0);
    },

    playUrl: function (url, title, artist) {
      return api.playList([{ url: url, name: title, artist: artist }], 0);
    },

    /* 语音模块入口: 一次搜索即播放，不依赖扫码/cookie */
    playByKeyword: function (keyword, cb) {
      mount();
      xhr('POST', '/api/music/search', { keyword: keyword }, function (d) {
        var ok = api.playList(d.results, 0);
        if (!ok) { note('没找到「' + keyword + '」或曲库不可达'); }
        if (cb) { cb(ok, d); }
      });
    },

    toggle: function () {
      mount();
      if (cur < 0) { return false; }
      if (audio.paused) { audio.play(); } else { audio.pause(); }
      return !audio.paused;
    },
    pause: function () { if (audio) { audio.pause(); } },
    resume: function () { if (audio && cur >= 0) { audio.play(); } },
    stop: function () {
      if (audio) { audio.pause(); audio.removeAttribute('src'); audio.load(); }
      cur = -1;
      emit();
    },
    next: function () {
      if (!list.length) { return false; }
      return playAt((cur + 1) % list.length);
    },
    prev: function () {
      if (!list.length) { return false; }
      return playAt((cur - 1 + list.length) % list.length);
    },
    setVolume: function (v) {
      mount();
      audio.volume = Math.max(0, Math.min(1, v));
    },
    onChange: function (cb) { if (cb) { callbacks.push(cb); } },
    state: state
  };

  global.R1Music = api;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }
})(window);
