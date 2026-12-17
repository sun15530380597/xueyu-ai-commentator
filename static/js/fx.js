/* ===================================================================
   雪语 · 特效层：雪花背景 + 时间轴能量可视化
   =================================================================== */
'use strict';

window.Xueyu = window.Xueyu || {};

/* ---------------- 雪花背景 ---------------- */
(function snowField() {
  document.addEventListener('DOMContentLoaded', function () {
    const cv = document.getElementById('snowfield');
    if (!cv) return;
    const ctx = cv.getContext('2d');
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let w = 0, h = 0, flakes = [];

    function resize() {
      const dpr = window.devicePixelRatio || 1;
      w = cv.width = Math.floor(window.innerWidth * dpr);
      h = cv.height = Math.floor(window.innerHeight * dpr);
      cv.style.width = window.innerWidth + 'px';
      cv.style.height = window.innerHeight + 'px';
      const count = Math.min(150, Math.round(window.innerWidth / 11));
      flakes = [];
      for (let i = 0; i < count; i++) {
        flakes.push({
          x: Math.random() * w,
          y: Math.random() * h,
          r: (Math.random() * 1.9 + 0.5) * dpr,
          vy: (Math.random() * 0.5 + 0.16) * dpr,
          vx: (Math.random() - 0.5) * 0.3 * dpr,
          a: Math.random() * 0.5 + 0.2,
          ph: Math.random() * Math.PI * 2
        });
      }
    }

    function tick() {
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < flakes.length; i++) {
        const f = flakes[i];
        f.ph += 0.01;
        f.y += f.vy;
        f.x += f.vx + Math.sin(f.ph) * 0.3;
        if (f.y > h + 6) { f.y = -6; f.x = Math.random() * w; }
        if (f.x < -6) f.x = w + 6;
        if (f.x > w + 6) f.x = -6;
        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(198,238,255,' + f.a + ')';
        ctx.fill();
      }
      requestAnimationFrame(tick);
    }

    resize();
    window.addEventListener('resize', resize);
    if (!reduce) requestAnimationFrame(tick);
  });
})();

/* ---------------- 时间轴绘制 ----------------
   data: 生成接口返回结果；progress: 0~1 播放进度
------------------------------------------------ */
window.Xueyu.drawTimeline = function (data, progress) {
  const cv = document.getElementById('timeline');
  const shell = document.getElementById('progressShell');
  if (!cv || !shell) return;
  const W = shell.clientWidth;
  const H = 38;
  if (!W) return;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.floor(W * dpr)) {
    cv.width = Math.floor(W * dpr);
    cv.height = Math.floor(H * dpr);
  }
  cv.style.height = H + 'px';
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  ctx.fillStyle = 'rgba(255,255,255,.05)';
  ctx.fillRect(0, 0, W, H);

  if (!data || !data.curve || !data.curve.length) return;
  const dur = data.stats.duration || 1;
  const pts = data.curve;

  // 已播放区域
  if (progress > 0) {
    ctx.fillStyle = 'rgba(94,224,255,.10)';
    ctx.fillRect(0, 0, W * Math.min(1, progress), H);
  }

  const hMax = Math.max(0.2, Math.max.apply(null, pts.map(function (p) { return p.v; })));
  const yOf = function (v) { return H - (v / hMax) * (H - 10) - 5; };

  // 面积填充
  ctx.beginPath();
  ctx.moveTo(0, H);
  for (let i = 0; i < pts.length; i++) {
    ctx.lineTo((pts[i].t / dur) * W, yOf(pts[i].v));
  }
  ctx.lineTo(W, H);
  ctx.closePath();
  const fill = ctx.createLinearGradient(0, 0, 0, H);
  fill.addColorStop(0, 'rgba(94,224,255,.45)');
  fill.addColorStop(1, 'rgba(94,224,255,.03)');
  ctx.fillStyle = fill;
  ctx.fill();

  // 曲线
  const line = ctx.createLinearGradient(0, 0, W, 0);
  line.addColorStop(0, 'rgba(94,224,255,.9)');
  line.addColorStop(0.55, 'rgba(126,240,200,.9)');
  line.addColorStop(1, 'rgba(124,107,255,.9)');
  ctx.beginPath();
  for (let i = 0; i < pts.length; i++) {
    const x = (pts[i].t / dur) * W;
    const y = yOf(pts[i].v);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }
  ctx.strokeStyle = line;
  ctx.lineWidth = 1.4;
  ctx.stroke();

  // 事件点
  const evs = data.events || [];
  for (let i = 0; i < evs.length; i++) {
    const ev = evs[i];
    const x = (ev.t / dur) * W;
    const y = yOf(ev.energy);
    const color = (data.colors && data.colors[ev.type]) || '#5ee0ff';
    ctx.beginPath();
    ctx.arc(x, y, 2.6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 8;
    ctx.fill();
    ctx.shadowBlur = 0;
  }

  // 播放头
  if (progress > 0) {
    const px = Math.min(W, W * progress);
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, H);
    ctx.strokeStyle = 'rgba(234,251,255,.9)';
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }
};
