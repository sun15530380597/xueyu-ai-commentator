/* ===================================================================
   雪语 · AI 冰雪赛事解说台  —— 前端交互主脚本
   =================================================================== */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const $$ = (sel, root) => Array.prototype.slice.call((root || document).querySelectorAll(sel));

  const state = {
    projects: [],
    voices: [],
    project: 'short_track',
    mode: 'public',
    videoId: null,
    videoName: '',
    result: null,
    lineIndex: -1,
    voiceOn: true,
    speaking: false,
    audio: null,
    ttsCache: {}
  };

  /* ---------------------- 通用工具 ---------------------- */
  let toastTimer = null;
  function toast(msg, ms) {
    const el = $('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, ms || 2600);
  }

  function showLoading(text) {
    const box = $('loading');
    if (!box) return;
    $('loadingText').textContent = text || '正在处理…';
    box.classList.remove('hidden');
  }
  function hideLoading() {
    const box = $('loading');
    if (box) box.classList.add('hidden');
  }

  function fmtTime(sec) {
    sec = Math.max(0, Number(sec) || 0);
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
  }

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function rateText(v) {
    if (v === 0) return '正常';
    return (v > 0 ? '快 ' : '慢 ') + Math.abs(v) + '%';
  }
  function rateArg(v) {
    return (v > 0 ? '+' : '') + v + '%';
  }

  /* ---------------------- 初始化 ---------------------- */
  async function init() {
    bindStatic();
    checkHealth();
    await loadProjects();
    updateHint();
  }

  async function checkHealth() {
    const pill = $('healthPill');
    try {
      const res = await fetch('/api/health');
      const data = await res.json();
      if (pill) {
        pill.classList.toggle('bad', !data.ok);
        pill.innerHTML = '<i class="dot"></i> ' + esc(data.ok ? '分析引擎就绪' : data.message);
      }
    } catch (e) {
      if (pill) {
        pill.classList.add('bad');
        pill.innerHTML = '<i class="dot"></i> 服务未连接';
      }
    }
  }

  async function loadProjects() {
    try {
      const res = await fetch('/api/projects');
      const data = await res.json();
      state.projects = data.projects || [];
      state.voices = data.voices || [];
      renderProjects();
      renderVoices();
    } catch (e) {
      toast('项目列表加载失败，请刷新页面');
    }
  }

  function renderProjects() {
    const grid = $('projectGrid');
    if (!grid) return;
    grid.innerHTML = state.projects.map(function (p) {
      const on = p.key === state.project ? ' active' : '';
      return '<button type="button" class="project-chip' + on + '" data-key="' + esc(p.key) + '" ' +
        'title="' + esc(p.tagline || '') + '">' +
        '<span class="ico">' + esc(p.icon || '❄') + '</span>' +
        '<span>' + esc(p.name) + '</span>' +
        '</button>';
    }).join('');
    grid.onclick = function (ev) {
      const btn = ev.target.closest('.project-chip');
      if (!btn) return;
      state.project = btn.dataset.key;
      renderProjects();
      updateHint();
    };
  }

  function renderVoices() {
    const sel = $('voiceSel');
    if (!sel) return;
    sel.innerHTML = state.voices.map(function (v) {
      return '<option value="' + esc(v.id) + '"' + (v.default ? ' selected' : '') + '>' + esc(v.name) + '</option>';
    }).join('');
  }

  function updateHint() {
    const hint = $('setupHint');
    const btn = $('generateBtn');
    if (!hint || !btn) return;
    if (!state.videoId) {
      hint.textContent = '请先在右侧导入一段比赛视频';
      btn.disabled = true;
    } else {
      hint.textContent = '已就绪：' + state.videoName + ' · 可随时重新生成';
      btn.disabled = false;
    }
  }

  /* ---------------------- 事件绑定 ---------------------- */
  function bindStatic() {
    // 模式切换
    const sw = $('modeSwitch');
    if (sw) {
      sw.onclick = function (ev) {
        const btn = ev.target.closest('button[data-mode]');
        if (!btn) return;
        state.mode = btn.dataset.mode;
        $$('button', sw).forEach(function (b) { b.classList.toggle('active', b === btn); });
        const tag = $('modeTag');
        if (tag) tag.textContent = state.mode === 'pro' ? '专业模式' : '大众模式';
      };
    }

    // 语速
    const rr = $('rateRange');
    if (rr) {
      rr.oninput = function () {
        const lab = $('rateVal');
        if (lab) lab.textContent = rateText(Number(rr.value));
      };
    }

    // 语音开关
    const vt = $('voiceToggle');
    if (vt) {
      vt.onchange = function () {
        state.voiceOn = vt.checked;
        if (!vt.checked) stopSpeech();
      };
    }

    // 上传
    const dz = $('dropzone');
    const fi = $('fileInput');
    if (dz && fi) {
      dz.onclick = function () { fi.click(); };
      fi.onchange = function () {
        if (fi.files && fi.files[0]) uploadFile(fi.files[0]);
      };
      ['dragenter', 'dragover'].forEach(function (t) {
        dz.addEventListener(t, function (e) {
          e.preventDefault();
          dz.classList.add('dragover');
        });
      });
      ['dragleave', 'drop'].forEach(function (t) {
        dz.addEventListener(t, function (e) {
          e.preventDefault();
          dz.classList.remove('dragover');
        });
      });
      dz.addEventListener('drop', function (e) {
        const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        if (f) uploadFile(f);
      });
    }

    // 生成
    const gb = $('generateBtn');
    if (gb) gb.onclick = generate;

    // 播放控制
    const pb = $('playBtn');
    const video = $('video');
    if (pb && video) {
      pb.onclick = function () {
        if (video.paused) video.play().catch(function () { });
        else video.pause();
      };
      video.addEventListener('play', function () {
        pb.textContent = '❚❚';
        pb.classList.add('playing');
      });
      video.addEventListener('pause', function () {
        pb.textContent = '▶';
        pb.classList.remove('playing');
        stopSpeech();
      });
      video.addEventListener('timeupdate', onTimeUpdate);
      video.addEventListener('loadedmetadata', function () {
        $('vDur').textContent = fmtTime(video.duration);
        drawAll();
      });
      video.addEventListener('ended', function () { stopSpeech(); });
      video.addEventListener('error', function () {
        toast('当前视频编码无法在浏览器中播放，建议转成 H.264 编码的 MP4 后重新导入', 4200);
      });
    }

    // 静音
    const mb = $('muteBtn');
    if (mb && video) {
      mb.onclick = function () {
        video.muted = !video.muted;
        mb.textContent = video.muted ? '🔇' : '🔈';
        mb.classList.toggle('muted', video.muted);
      };
    }

    // 进度条点击定位
    const shell = $('progressShell');
    if (shell && video) {
      shell.onclick = function (ev) {
        const rect = shell.getBoundingClientRect();
        const ratio = Math.min(1, Math.max(0, (ev.clientX - rect.left) / rect.width));
        if (isFinite(video.duration) && video.duration > 0) {
          video.currentTime = ratio * video.duration;
          drawAll();
        }
      };
    }

    // 导出
    const eb = $('exportBtn');
    if (eb) eb.onclick = exportScript;

    window.addEventListener('resize', function () { drawAll(); });
  }

  /* ---------------------- 上传 ---------------------- */
  async function uploadFile(file) {
    if (!/^video\//.test(file.type) && !/\.(mp4|mov|m4v|avi|mkv|webm|flv|wmv)$/i.test(file.name)) {
      toast('请选择视频文件');
      return;
    }
    if (file.size > 2 * 1024 * 1024 * 1024) {
      toast('文件超过 2GB，请压缩后再上传');
      return;
    }
    showLoading('正在导入素材…');
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/api/upload', { method: 'POST', body: fd });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || '上传失败');

      state.videoId = data.video_id;
      state.videoName = data.name;
      state.result = null;

      const video = $('video');
      video.src = data.url;
      $('dropzone').classList.add('hidden');
      $('playerCard').classList.remove('hidden');
      const badge = $('vProject');
      if (badge) badge.textContent = '素材已就绪';
      updateHint();
      hideLoading();
      toast('素材导入成功，开始生成解说…');
      setTimeout(generate, 260);
    } catch (e) {
      hideLoading();
      toast(e.message || '上传失败');
    }
  }

  /* ---------------------- 生成解说 ---------------------- */
  async function generate() {
    if (!state.videoId) { toast('请先导入视频'); return; }
    const athletesRaw = ($('athletes') && $('athletes').value) || '';
    const athletes = athletesRaw.split(/[,，\n]/).map(function (s) { return s.trim(); }).filter(Boolean);

    showLoading('正在分析画面节奏…');
    try {
      const res = await fetch('/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          video_id: state.videoId,
          project: state.project,
          mode: state.mode,
          athletes: athletes,
          event_name: ($('eventName') && $('eventName').value) || ''
        })
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || '生成失败');
      state.result = data;
      state.lineIndex = -1;
      state.ttsCache = {};
      renderAll();
      hideLoading();
      toast('解说生成完成：' + data.script.length + ' 条，用时 ' + data.elapsed + 's');
    } catch (e) {
      hideLoading();
      toast(e.message || '生成失败');
    }
  }

  /* ---------------------- 渲染 ---------------------- */
  function renderAll() {
    const d = state.result;
    if (!d) return;
    const badge = $('vProject');
    if (badge) badge.textContent = (d.project.icon || '❄') + ' ' + d.project.name;
    renderMetrics();
    renderScript();
    renderHighlights();
    renderProjectInfo();
    renderTypeBars();
    drawAll();
    updateSubtitle(-1);
  }

  function renderMetrics() {
    const box = $('metrics');
    if (!box) return;
    const s = state.result.stats;
    const items = [
      ['时长', s.duration.toFixed(1) + 's'],
      ['分辨率', s.resolution],
      ['节奏点', s.key_events + ' 个'],
      ['场景切换', s.scene_cuts + ' 次'],
      ['画面强度', Math.round(s.avg_intensity * 100) + '%'],
      ['覆盖度', state.result.summary.coverage_pct + '%']
    ];
    box.innerHTML = items.map(function (it) {
      return '<div class="metric"><div class="k">' + esc(it[0]) + '</div>' +
        '<div class="v">' + esc(it[1]) + '</div></div>';
    }).join('');
  }

  function renderScript() {
    const list = $('scriptList');
    if (!list) return;
    const tag = $('modeTag');
    if (tag) tag.textContent = state.result.summary.mode_name;
    list.innerHTML = state.result.script.map(function (line, i) {
      return '<div class="script-item" data-i="' + i + '" data-t="' + line.t + '">' +
        '<span class="time">' + fmtTime(line.t) + '</span>' +
        '<span class="body">' +
        '<span class="label" style="color:' + esc(lineColor(line.type)) + '">' + esc(line.label) + '</span>' +
        '<span class="text">' + esc(line.text) + '</span>' +
        '</span></div>';
    }).join('');
    list.onclick = function (ev) {
      const item = ev.target.closest('.script-item');
      if (!item) return;
      const t = Number(item.dataset.t) || 0;
      const video = $('video');
      if (video && isFinite(video.duration)) {
        video.currentTime = Math.max(0, Math.min(video.duration - 0.05, t));
        if (video.paused) video.play().catch(function () { });
      }
    };
  }

  function lineColor(type) {
    const colors = (state.result && state.result.colors) || {};
    return colors[type] || '#5ee0ff';
  }

  function renderHighlights() {
    const box = $('highlightList');
    if (!box) return;
    const hs = state.result.highlights || [];
    if (!hs.length) {
      box.innerHTML = '<p class="empty">暂未识别到足够强烈的高光片段</p>';
      return;
    }
    box.innerHTML = hs.map(function (h, i) {
      return '<div class="hl-item" data-t="' + h.start + '">' +
        '<span class="hl-idx">0' + (i + 1) + '</span>' +
        '<div class="hl-main"><div class="t">' + esc(h.label || h.type || '高光') + '</div>' +
        '<div class="s">' + fmtTime(h.start) + ' – ' + fmtTime(h.end) + ' · ' + esc(h.spec) +
        ' · 强度 ' + Math.round(h.energy * 100) + '</div></div>' +
        '</div>';
    }).join('');
    box.onclick = function (ev) {
      const item = ev.target.closest('.hl-item');
      if (!item) return;
      const video = $('video');
      if (video && isFinite(video.duration)) {
        video.currentTime = Math.max(0, Math.min(video.duration - 0.05, Number(item.dataset.t) || 0));
        if (video.paused) video.play().catch(function () { });
      }
    };
  }

  function renderProjectInfo() {
    const box = $('projectInfo');
    if (!box) return;
    const p = state.result.project;
    const s = state.result.stats;
    const rows = [
      ['项目', p.icon + ' ' + p.name],
      ['场地', p.venue],
      ['素材', state.videoName],
      ['分析帧数', s.frames + ' 帧 / ' + s.sample_points + ' 采样点'],
      ['事件频率', s.event_rate + ' 个/分钟']
    ];
    box.innerHTML = rows.map(function (r) {
      return '<div>' + esc(r[0]) + '：<b>' + esc(r[1]) + '</b></div>';
    }).join('');
  }

  function renderTypeBars() {
    const box = $('typeBars');
    if (!box) return;
    const by = state.result.summary.by_type || {};
    const meta = {};
    (state.result.event_meta || []).forEach(function (e) { meta[e.key] = e; });
    const keys = Object.keys(by).sort(function (a, b) { return by[b] - by[a]; });
    if (!keys.length) { box.innerHTML = '<p class="empty">暂无事件分布</p>'; return; }
    const max = Math.max.apply(null, keys.map(function (k) { return by[k]; }));
    box.innerHTML = keys.map(function (k) {
      const label = (meta[k] && meta[k].label) || k;
      const color = lineColor(k);
      const pct = Math.round((by[k] / max) * 100);
      return '<div class="type-bar">' +
        '<span>' + esc(label) + '</span>' +
        '<span class="track"><i class="fill" style="width:' + Math.max(8, pct) + '%;background:' + color + '"></i></span>' +
        '<span class="n">' + by[k] + '</span>' +
        '</div>';
    }).join('');
  }

  /* ---------------------- 播放同步 ---------------------- */
  function drawAll() {
    const video = $('video');
    const d = state.result;
    if (!video || !d) {
      if (window.Xueyu && window.Xueyu.drawTimeline) window.Xueyu.drawTimeline(null, 0);
      return;
    }
    const dur = isFinite(video.duration) && video.duration > 0 ? video.duration : (d.stats.duration || 1);
    const ratio = Math.min(1, video.currentTime / dur);
    if (window.Xueyu && window.Xueyu.drawTimeline) window.Xueyu.drawTimeline(d, ratio);
    const ph = $('playhead');
    if (ph) ph.style.left = (ratio * 100) + '%';
  }

  function onTimeUpdate() {
    const video = $('video');
    const d = state.result;
    if (!video || !d) return;
    $('vCur').textContent = fmtTime(video.currentTime);
    drawAll();

    const t = video.currentTime;
    let idx = -1;
    for (let i = 0; i < d.script.length; i++) {
      if (d.script[i].t <= t + 0.05) idx = i; else break;
    }
    if (idx !== state.lineIndex) {
      state.lineIndex = idx;
      updateSubtitle(idx);
      highlightLine(idx);
      if (idx >= 0 && state.voiceOn && !video.paused) speakLine(idx);
    }
  }

  function updateSubtitle(idx) {
    const sub = $('subtitle');
    const meta = $('subMeta');
    if (!sub) return;
    const d = state.result;
    if (!d || idx < 0 || !d.script[idx]) {
      sub.textContent = d ? '解说就绪，点击播放开始播报' : '';
      sub.classList.remove('show');
      if (meta) meta.textContent = '';
      return;
    }
    const line = d.script[idx];
    sub.textContent = line.text;
    sub.classList.remove('show');
    void sub.offsetWidth;
    sub.classList.add('show');
    if (meta) meta.textContent = line.label + ' · ' + fmtTime(line.t);
  }

  function highlightLine(idx) {
    const list = $('scriptList');
    if (!list) return;
    $$('.script-item', list).forEach(function (el, i) {
      el.classList.toggle('active', i === idx);
    });
    const cur = list.querySelector('.script-item.active');
    if (cur) {
      const top = cur.offsetTop - list.clientHeight / 2 + cur.clientHeight / 2;
      list.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
    }
  }

  /* ---------------------- 语音 ---------------------- */
  function speakLine(idx) {
    const d = state.result;
    if (!d || !d.script[idx]) return;
    const line = d.script[idx];
    if (state.ttsCache[idx]) { playAudio(state.ttsCache[idx]); return; }

    const voice = ($('voiceSel') && $('voiceSel').value) || 'zh-CN-YunyangNeural';
    const rate = rateArg(Number(($('rateRange') && $('rateRange').value) || 0));

    fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: line.text, voice: voice, rate: rate })
    }).then(function (r) { return r.json(); }).then(function (data) {
      if (data && data.ok && data.url) {
        state.ttsCache[idx] = data.url;
        playAudio(data.url);
      } else {
        browserSpeak(line.text);
      }
    }).catch(function () {
      browserSpeak(line.text);
    });
  }

  function playAudio(url) {
    stopSpeech();
    const audio = new Audio(url);
    state.audio = audio;
    state.speaking = true;
    audio.play().catch(function () { state.speaking = false; });
    audio.onended = function () { state.speaking = false; };
  }

  function browserSpeak(text) {
    if (!('speechSynthesis' in window)) return;
    stopSpeech();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'zh-CN';
    u.rate = 1 + Number(($('rateRange') && $('rateRange').value) || 0) / 100;
    window.speechSynthesis.speak(u);
    state.speaking = true;
  }

  function stopSpeech() {
    state.speaking = false;
    if (state.audio) {
      try { state.audio.pause(); } catch (e) { }
      state.audio = null;
    }
    if ('speechSynthesis' in window) {
      try { window.speechSynthesis.cancel(); } catch (e) { }
    }
  }

  /* ---------------------- 导出 ---------------------- */
  async function exportScript() {
    const d = state.result;
    if (!d) { toast('请先生成解说'); return; }
    const tip = $('exportTip');
    try {
      const res = await fetch('/api/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          script: d.script,
          stats: d.stats,
          meta: {
            event_name: d.event_name,
            project: d.project.name,
            mode: d.summary.mode
          }
        })
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || '导出失败');
      if (tip) {
        tip.textContent = '已导出：' + data.txt.split(/[\\/]/).pop();
        tip.title = data.txt;
      }
      toast('解说稿已导出到 runtime_data/exports');
    } catch (e) {
      toast(e.message || '导出失败');
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
