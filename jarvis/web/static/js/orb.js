/**
 * J.A.R.V.I.S. Core Visualizer
 * Esfera de partículas 3D (Fibonacci) + anillos orbitales de telemetría + onda reactiva al audio.
 */
(() => {
  const canvas = document.getElementById("core-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  const PARTICLE_COUNT = 820;
  const particles = [];
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const y = 1 - (i / (PARTICLE_COUNT - 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = i * 2.399963229728653;
    particles.push({
      x: Math.cos(theta) * r,
      y,
      z: Math.sin(theta) * r,
      phase: Math.random() * Math.PI * 2,
    });
  }

  const MODE_COLORS = {
    starting: [56, 189, 248],
    idle: [56, 189, 248],
    listening: [45, 212, 191],
    thinking: [245, 158, 11],
    speaking: [45, 212, 191],
    error: [248, 113, 113],
  };

  const state = {
    mode: "starting",
    targetLevel: 0,
    level: 0,
    angleY: 0,
    angleX: 0.25,
    ringRot: 0,
    color: [56, 189, 248],
  };

  window.JarvisCore = {
    setMode(mode) {
      state.mode = mode || "idle";
    },
    setLevel(level) {
      state.targetLevel = Math.max(0, Math.min(1, Number(level) || 0));
    },
  };

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function render(now) {
    requestAnimationFrame(render);

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = window.innerWidth;
    const height = window.innerHeight;
    if (canvas.width !== Math.floor(width * dpr) || canvas.height !== Math.floor(height * dpr)) {
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const targetColor = MODE_COLORS[state.mode] || MODE_COLORS.idle;
    for (let c = 0; c < 3; c++) {
      state.color[c] = lerp(state.color[c], targetColor[c], 0.06);
    }
    const [cr, cg, cb] = state.color.map((v) => Math.round(v));

    state.level = lerp(state.level, state.targetLevel, 0.24);
    const speedFactor =
      state.mode === "thinking" ? 0.022 : state.mode === "speaking" ? 0.01 : 0.0035;
    state.angleY += speedFactor;
    state.ringRot += state.mode === "thinking" ? 0.018 : 0.004;

    const cx = width * 0.5;
    const cy = width <= 1080 ? 225 : height * 0.42;
    const baseR = Math.min(width, height) * (width <= 1080 ? 0.19 : 0.2);

    // Resplandor ambiental suave del núcleo
    const glow = ctx.createRadialGradient(cx, cy, baseR * 0.1, cx, cy, baseR * 1.9);
    glow.addColorStop(0, `rgba(${cr}, ${cg}, ${cb}, ${(0.16 + state.level * 0.18).toFixed(3)})`);
    glow.addColorStop(0.55, `rgba(${cr}, ${cg}, ${cb}, 0.04)`);
    glow.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(cx, cy, baseR * 1.9, 0, Math.PI * 2);
    ctx.fill();

    // Anillos orbitales de telemetría
    ctx.save();
    ctx.translate(cx, cy);

    // Anillo exterior segmentado
    ctx.rotate(state.ringRot);
    ctx.strokeStyle = `rgba(${cr}, ${cg}, ${cb}, 0.24)`;
    ctx.lineWidth = 1.25;
    for (let s = 0; s < 4; s++) {
      const start = s * (Math.PI / 2) + 0.18;
      ctx.beginPath();
      ctx.arc(0, 0, baseR * (1.28 + state.level * 0.08), start, start + 1.05);
      ctx.stroke();
    }

    // Anillo interior contrarrotatorio
    ctx.rotate(-state.ringRot * 2.4);
    ctx.strokeStyle = `rgba(${cr}, ${cg}, ${cb}, 0.36)`;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 10]);
    ctx.beginPath();
    ctx.arc(0, 0, baseR * (1.13 + state.level * 0.12), 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    // Esfera de partículas 3D
    const cosY = Math.cos(state.angleY);
    const sinY = Math.sin(state.angleY);
    const cosX = Math.cos(state.angleX);
    const sinX = Math.sin(state.angleX);
    const pulseWave = now * 0.006;

    for (let i = 0; i < PARTICLE_COUNT; i++) {
      const p = particles[i];
      const rx = p.x * cosY - p.z * sinY;
      const rz = p.x * sinY + p.z * cosY;
      const ry = p.y * cosX - rz * sinX;
      const z2 = p.y * sinX + rz * cosX;

      const wave = 1 + state.level * 0.38 * (0.45 + 0.55 * Math.sin(p.phase + pulseWave));
      const breathe = 1 + 0.025 * Math.sin(now * 0.002 + p.phase);
      const radius = baseR * wave * breathe;

      const depth = (z2 + 1) * 0.5; // 0..1
      const alpha = (0.14 + depth * 0.78).toFixed(2);
      const size = 1.1 + depth * (1.5 + state.level * 1.1);

      ctx.fillStyle = `rgba(${cr}, ${cg}, ${cb}, ${alpha})`;
      ctx.fillRect(cx + rx * radius, cy + ry * radius, size, size);
    }
  }

  requestAnimationFrame(render);
})();
