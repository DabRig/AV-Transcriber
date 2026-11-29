/* AV Transcriber — living starfield behind the whole app.
   - Three depths of stars drifting slowly, with a gentle twinkle.
   - A big spiral galaxy, very faint, turning very slowly.
   - Shooting stars, the odd bright fireball, a slow comet now and then,
     and Voyager 1 drifting across the top, barely visible.
   Light on the computer: ~30 frames a second, pauses when the window is hidden,
   and stays still (stars and galaxy only) if "Reduce motion" is on. */
(() => {
  "use strict";
  const canvas = document.getElementById("stars");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const LAYERS = [
    { count: 320, size: [0.4, 0.85], speed: 0.6, alpha: [0.3, 0.6] },   // far
    { count: 130, size: [0.75, 1.3], speed: 1.4, alpha: [0.5, 0.85] },  // middle
    { count: 40, size: [1.25, 2.0], speed: 2.6, alpha: [0.75, 1.0] },   // near
  ];
  const TINTS = ["255,255,255", "214,232,255", "170,214,255", "120,200,255", "205,190,255"];
  const GALAXY = {
    alpha: 0.2,                  // how visible it is: keep it faint
    turn: (Math.PI * 2) / 900,   // one full turn every 15 minutes
    tilt: -0.42, flatten: 0.42,  // seen at an angle, like a real spiral
  };
  let stars = [], w = 0, h = 0, dpr = 1, last = 0;
  let galaxy = null, galaxyAngle = Math.random() * Math.PI * 2;
  let meteors = [], comet = null, probe = null;
  let nextMeteor = 0, nextFireball = 0, nextComet = 0, nextProbe = 0;

  const rand = (a, b) => a + Math.random() * (b - a);
  const gauss = () => (Math.random() + Math.random() + Math.random() - 1.5) / 1.5;

  // ---------------------------------------------------------------- galaxy
  // Drawn once into its own canvas; each frame only rotates that picture.
  function buildGalaxy() {
    const size = 1000, R = size / 2;
    const g = document.createElement("canvas");
    g.width = g.height = size;
    const c = g.getContext("2d");
    c.translate(R, R);
    c.globalCompositeOperation = "lighter";
    const blob = (x, y, br, col, a) => {
      const grad = c.createRadialGradient(x, y, 0, x, y, br);
      grad.addColorStop(0, `rgba(${col},${a})`);
      grad.addColorStop(1, `rgba(${col},0)`);
      c.fillStyle = grad;
      c.fillRect(x - br, y - br, br * 2, br * 2);
    };
    // Two arms on a logarithmic spiral (r grows with the angle), like real galaxies.
    const SPAN = 7.2, GROW = 0.33, r0 = R * 0.09;
    const armPoint = (arm, f, spread) => {
      const th = f * SPAN;
      const r = Math.min(r0 * Math.exp(GROW * th), R * 0.98);
      const a = th + arm * Math.PI + gauss() * spread;
      const rr = r + gauss() * (R * 0.025 + r * 0.12);
      return [Math.cos(a) * rr, Math.sin(a) * rr, r / R];
    };
    blob(0, 0, R * 0.95, "90,120,220", 0.07);            // faint disc of the whole galaxy
    for (let i = 0; i < 520; i++) {                       // soft glow along the arms
      const [x, y, t] = armPoint(i % 2, Math.random(), 0.22);
      blob(x, y, rand(28, 80) * (1.1 - t * 0.4), t < 0.3 ? "210,195,255" : "120,165,255", 0.035);
    }
    for (let i = 0; i < 9000; i++) {                      // tiny stars, scattering towards the edge
      const [x, y, t] = armPoint(i % 2, Math.random() ** 0.9, rand(0.2, 0.45));
      const pink = Math.random() < 0.02;                  // star-forming regions
      const col = pink ? "255,150,220" : t < 0.25 ? "255,232,205" : t < 0.55 ? "215,225,255" : "150,190,255";
      c.fillStyle = `rgba(${col},${rand(0.12, 0.5)})`;
      const sz = pink ? rand(1.3, 2.4) : rand(0.5, 1.4);
      c.fillRect(x, y, sz, sz);
    }
    for (let i = 0; i < 2200; i++) {                      // a sprinkle between the arms
      const a = Math.random() * Math.PI * 2, r = R * Math.random() ** 1.6 * 0.9;
      c.fillStyle = `rgba(200,210,255,${rand(0.08, 0.3)})`;
      c.fillRect(Math.cos(a) * r, Math.sin(a) * r, 0.8, 0.8);
    }
    blob(0, 0, R * 0.38, "255,225,205", 0.35);             // bright core
    blob(0, 0, R * 0.12, "255,245,235", 0.5);
    return g;
  }
  function drawGalaxy() {
    if (!galaxy) return;
    const R = Math.max(w, h) * 0.46;
    ctx.save();
    ctx.globalAlpha = GALAXY.alpha;
    ctx.translate(w * 0.66, h * 0.48);
    ctx.rotate(GALAXY.tilt);
    ctx.scale(1, GALAXY.flatten);
    ctx.rotate(galaxyAngle);
    ctx.drawImage(galaxy, -R, -R, R * 2, R * 2);
    ctx.restore();
  }

  // ---------------------------------------------------------------- stars
  function resize() {
    const rect = canvas.getBoundingClientRect();
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = rect.width; h = rect.height;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const area = (w * h) / (1320 * 860);  // density stays the same at any window size
    stars = [];
    LAYERS.forEach((layer, depth) => {
      for (let i = 0; i < Math.round(layer.count * area); i++) {
        stars.push({
          x: Math.random() * w, y: Math.random() * h, depth,
          r: rand(...layer.size), a: rand(...layer.alpha),
          tw: rand(0.4, 1.6), ph: Math.random() * Math.PI * 2,
          tint: TINTS[Math.floor(Math.random() * TINTS.length)],
          v: layer.speed,
        });
      }
    });
    if (!galaxy) galaxy = buildGalaxy();
    if (still) draw(0);
  }

  // ---------------------------------------------------------------- visitors
  function launchMeteor(fireball) {
    const fromLeft = Math.random() < 0.5;
    const speed = fireball ? rand(380, 520) : rand(560, 800);
    const angle = rand(0.25, 0.55);
    meteors.push({
      x: fromLeft ? rand(-40, w * 0.45) : rand(w * 0.55, w + 40), y: rand(-20, h * 0.4),
      vx: (fromLeft ? 1 : -1) * speed * Math.cos(angle), vy: speed * Math.sin(angle),
      life: 0, max: fireball ? rand(1.3, 1.8) : rand(0.6, 1.1),
      fireball, tail: fireball ? 0.22 : 0.12, width: fireball ? 2.4 : 1.3,
    });
  }

  function drawMeteor(m) {
    const k = m.life / m.max;
    const fade = k < 0.15 ? k / 0.15 : 1 - (k - 0.15) / 0.85;
    const tx = m.x - m.vx * m.tail, ty = m.y - m.vy * m.tail;
    const grad = ctx.createLinearGradient(m.x, m.y, tx, ty);
    grad.addColorStop(0, m.fireball ? `rgba(255,236,200,${0.95 * fade})` : `rgba(220,240,255,${0.9 * fade})`);
    grad.addColorStop(0.35, m.fireball ? `rgba(255,170,90,${0.45 * fade})` : `rgba(140,215,255,${0.3 * fade})`);
    grad.addColorStop(1, "rgba(79,216,255,0)");
    ctx.globalAlpha = 1;
    ctx.strokeStyle = grad;
    ctx.lineWidth = m.width;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(m.x, m.y);
    ctx.lineTo(tx, ty);
    ctx.stroke();
    if (m.fireball) {  // glowing head
      const head = ctx.createRadialGradient(m.x, m.y, 0, m.x, m.y, 9);
      head.addColorStop(0, `rgba(255,250,235,${0.9 * fade})`);
      head.addColorStop(1, "rgba(255,190,120,0)");
      ctx.fillStyle = head;
      ctx.fillRect(m.x - 9, m.y - 9, 18, 18);
    }
  }

  function launchComet() {
    const fromLeft = Math.random() < 0.5;
    const crossing = rand(45, 70);  // seconds to cross the window: slow and calm
    const x0 = fromLeft ? -120 : w + 120, x1 = fromLeft ? w + 120 : -120;
    const y0 = rand(h * 0.08, h * 0.45), y1 = y0 + rand(-h * 0.15, h * 0.25);
    comet = { x: x0, y: y0, vx: (x1 - x0) / crossing, vy: (y1 - y0) / crossing, life: 0, max: crossing };
  }

  function drawComet(cm) {
    const k = cm.life / cm.max;
    const fade = Math.min(1, k * 6, (1 - k) * 6) * 0.55;
    const len = Math.hypot(cm.vx, cm.vy), ux = -cm.vx / len, uy = -cm.vy / len;  // tail points back
    // dust tail: wide, soft, gently curved
    ctx.save();
    ctx.translate(cm.x, cm.y);
    ctx.rotate(Math.atan2(uy, ux));
    const dust = ctx.createLinearGradient(0, 0, 240, 0);
    dust.addColorStop(0, `rgba(235,240,255,${0.35 * fade})`);
    dust.addColorStop(1, "rgba(200,210,255,0)");
    ctx.fillStyle = dust;
    ctx.beginPath();
    ctx.moveTo(0, -2);
    ctx.quadraticCurveTo(120, -7, 240, 18);
    ctx.lineTo(240, 44);
    ctx.quadraticCurveTo(110, 14, 0, 2.5);
    ctx.closePath();
    ctx.fill();
    // ion tail: thin, straight and blue
    const ion = ctx.createLinearGradient(0, 0, 340, 0);
    ion.addColorStop(0, `rgba(120,210,255,${0.5 * fade})`);
    ion.addColorStop(1, "rgba(79,216,255,0)");
    ctx.strokeStyle = ion;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(340, -4);
    ctx.stroke();
    ctx.restore();
    // glowing coma
    const coma = ctx.createRadialGradient(cm.x, cm.y, 0, cm.x, cm.y, 10);
    coma.addColorStop(0, `rgba(240,250,255,${fade * 1.6})`);
    coma.addColorStop(0.3, `rgba(170,225,255,${fade * 0.6})`);
    coma.addColorStop(1, "rgba(120,200,255,0)");
    ctx.fillStyle = coma;
    ctx.fillRect(cm.x - 10, cm.y - 10, 20, 20);
  }

  // Voyager 1: a tiny silhouette (dish, body, booms) drifting along the top edge.
  function launchProbe() {
    const fromLeft = Math.random() < 0.5;
    const crossing = rand(110, 150);
    probe = {
      x: fromLeft ? -40 : w + 40, y: rand(h * 0.04, h * 0.13),
      vx: (fromLeft ? 1 : -1) * (w + 80) / crossing, vy: rand(-2, 2),
      life: 0, max: crossing, spin: rand(-0.04, 0.04), angle: rand(-0.6, 0.6),
    };
  }

  function drawProbe(p) {
    const k = p.life / p.max;
    const fade = Math.min(1, k * 8, (1 - k) * 8) * 0.32;  // barely visible
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(p.angle);
    ctx.globalAlpha = fade;
    ctx.strokeStyle = "rgb(215,225,240)";
    ctx.fillStyle = "rgb(215,225,240)";
    ctx.lineWidth = 0.7;
    // high-gain dish, seen slightly from the side
    ctx.beginPath();
    ctx.ellipse(0, 0, 5.5, 2.2, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(0, -4.5);  // feed horn
    ctx.stroke();
    // body below the dish
    ctx.fillRect(-1.8, 2, 3.6, 2.6);
    // magnetometer boom (long and thin) and the power boom with its three cylinders
    ctx.beginPath();
    ctx.moveTo(1.8, 3); ctx.lineTo(19, 7.5);
    ctx.moveTo(-1.8, 3.5); ctx.lineTo(-9, 6.5);
    ctx.stroke();
    for (let i = 0; i < 3; i++) ctx.fillRect(-5 - i * 1.6, 4.6 + i * 0.65, 1.2, 1.2);
    ctx.restore();
    // a faint glint now and then, as sunlight catches the dish
    const glint = Math.max(0, Math.sin(p.life * 0.7)) ** 24;
    if (glint > 0.02) {
      ctx.globalAlpha = glint * 0.6;
      ctx.fillStyle = "rgb(255,255,255)";
      ctx.fillRect(p.x - 6, p.y - 0.3, 12, 0.6);
      ctx.fillRect(p.x - 0.3, p.y - 6, 0.6, 12);
    }
  }

  // ---------------------------------------------------------------- frame
  function draw(t) {
    ctx.clearRect(0, 0, w, h);
    drawGalaxy();
    for (const s of stars) {
      const twinkle = still ? 1 : 0.65 + 0.35 * Math.sin(t * s.tw + s.ph);
      ctx.globalAlpha = s.a * twinkle;
      ctx.fillStyle = `rgb(${s.tint})`;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fill();
      if (s.depth === 2 && s.r > 1.5) {  // brightest stars get a soft cross glint
        ctx.globalAlpha = s.a * twinkle * 0.35;
        ctx.fillRect(s.x - s.r * 3, s.y - 0.4, s.r * 6, 0.8);
        ctx.fillRect(s.x - 0.4, s.y - s.r * 3, 0.8, s.r * 6);
      }
    }
    if (probe) drawProbe(probe);
    if (comet) drawComet(comet);
    for (const m of meteors) drawMeteor(m);
    ctx.globalAlpha = 1;
  }

  function move(obj, dt) {
    obj.life += dt;
    obj.x += obj.vx * dt;
    obj.y += obj.vy * dt;
    return obj.life <= obj.max;
  }

  function step(now) {
    requestAnimationFrame(step);
    if (document.hidden || now - last < 33) return;  // ~30 fps is plenty for drifting stars
    const dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    const t = now / 1000;
    for (const s of stars) {  // slow drift down and to the left, nearer stars faster
      s.x -= s.v * dt * 2.2;
      s.y += s.v * dt * 0.9;
      if (s.x < -2) s.x += w + 4;
      if (s.y > h + 2) s.y -= h + 4;
    }
    galaxyAngle += GALAXY.turn * dt;

    meteors = meteors.filter((m) => move(m, dt));
    if (comet && !move(comet, dt)) comet = null;
    if (probe) {
      probe.angle += probe.spin * dt;
      if (!move(probe, dt)) probe = null;
    }
    if (!nextMeteor) {  // first visitors arrive a little after the app opens
      nextMeteor = t + rand(4, 9);
      nextFireball = t + rand(40, 80);
      nextComet = t + rand(25, 60);
      nextProbe = t + rand(15, 35);
    }
    if (t > nextMeteor) { launchMeteor(false); nextMeteor = t + rand(8, 20); }
    if (t > nextFireball) { launchMeteor(true); nextFireball = t + rand(45, 110); }
    if (t > nextComet && !comet) { launchComet(); nextComet = t + rand(90, 180); }
    if (t > nextProbe && !probe) { launchProbe(); nextProbe = t + rand(200, 320); }
    draw(t);
  }

  window.addEventListener("resize", resize);
  resize();
  if (!still) requestAnimationFrame(step);
})();
