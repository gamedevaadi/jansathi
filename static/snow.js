(() => {
  "use strict";

  /**
   * Lightweight decorative snowfall on a fixed canvas.
   * - Never blocks clicks or text selection (CSS pointer-events: none).
   * - Respects prefers-reduced-motion by drawing one calm static frame.
   * - Pauses while the tab is hidden and caps device pixel ratio at 2.
   */
  const canvas = document.getElementById("snow-canvas");
  if (!canvas) return;

  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  const MAX_FLAKES = 60;

  let width = 0;
  let height = 0;
  let flakes = [];
  let rafId = null;
  let lastTs = 0;
  let elapsed = 0;
  let resizeTimer = null;

  const rand = (min, max) => min + Math.random() * (max - min);

  function makeFlake(randomY) {
    const depth = Math.random(); // 0 = distant tiny flake, 1 = nearer larger flake
    const radius = 1 + depth * 2.1;
    return {
      x: Math.random() * width,
      y: randomY ? Math.random() * height : -radius * 3,
      r: radius,
      depth,
      vy: 16 + depth * 40,
      vx: rand(-7, 7),
      sway: rand(8, 22),
      swaySpeed: rand(0.45, 1.05),
      phase: Math.random() * Math.PI * 2,
      alpha: 0.42 + depth * 0.4,
    };
  }

  function resize() {
    width = window.innerWidth;
    height = window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(width * dpr));
    canvas.height = Math.max(1, Math.round(height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const target = Math.max(24, Math.min(MAX_FLAKES, Math.round((width * height) / 24000)));
    while (flakes.length > target) flakes.pop();
    while (flakes.length < target) flakes.push(makeFlake(true));

    if (motionQuery.matches) draw(0);
  }

  function draw(dt) {
    ctx.clearRect(0, 0, width, height);
    ctx.shadowColor = "rgba(96, 150, 240, 0.55)";
    ctx.shadowBlur = 5;

    for (const f of flakes) {
      if (dt > 0) {
        f.y += f.vy * dt;
        f.x += (f.vx + Math.sin(elapsed * f.swaySpeed + f.phase) * f.sway) * dt;

        if (f.y - f.r > height + 4) {
          const fresh = makeFlake(false);
          Object.assign(f, fresh);
          f.x = Math.random() * width;
        }
        if (f.x < -24) f.x = width + 20;
        else if (f.x > width + 24) f.x = -20;
      }

      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(226, 239, 255, ${f.alpha.toFixed(3)})`;
      ctx.fill();
    }
  }

  function stop() {
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
    lastTs = 0;
  }

  function frame(ts) {
    rafId = null;
    if (motionQuery.matches || document.hidden) return;

    if (!lastTs) lastTs = ts;
    const dt = Math.min(Math.max((ts - lastTs) / 1000, 0), 0.05);
    lastTs = ts;
    elapsed += dt;
    draw(dt);
    rafId = window.requestAnimationFrame(frame);
  }

  function start() {
    stop();
    if (motionQuery.matches) {
      draw(0);
      return;
    }
    rafId = window.requestAnimationFrame(frame);
  }

  window.addEventListener("resize", () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      resize();
      if (motionQuery.matches) draw(0);
    }, 120);
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
    else start();
  });

  if (typeof motionQuery.addEventListener === "function") {
    motionQuery.addEventListener("change", () => {
      resize();
      start();
    });
  }

  resize();
  start();
})();
