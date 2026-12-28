/* Finals Studio • Canvas score, 1600 × 900. No clocks, fonts, images or scripts fetched. */
(() => {
  "use strict";
  const PI = Math.PI,
    TAU = 2 * PI;
  const font = '"Aptos","Inter","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif';
  const clamp = (n, a = 0, b = 1) => Math.max(a, Math.min(n, b));
  const smooth = (x) => {
    x = clamp(x);
    return x * x * (3 - 2 * x);
  };
  const lerp = (a, b, p) => a + (b - a) * p;
  const two = (n) => String(n).padStart(2, "0");
  const palettes = {
    ambient: {
      bg: "#061422",
      bg2: "#082d3b",
      ink: "#f1fbff",
      dim: "#90b8c4",
      accent: "#61f4d2",
      gold: "#ffd58b",
      coral: "#ff8b75",
      pale: "#214655",
      deep: "#061926",
      white: "#ffffff",
    },
    lesson: {
      bg: "#faf9f2",
      bg2: "#e5f4ef",
      ink: "#102f3b",
      dim: "#526e77",
      accent: "#027466",
      gold: "#ad6319",
      coral: "#c64929",
      pale: "#bbd6d3",
      deep: "#ffffff",
      white: "#ffffff",
    },
  };
  function splitLines(g, str, width) {
    const lines = [];
    let line = "";
    for (const token of Array.from(str.replace(/\s+/g, " ").trim())) {
      if (
        line &&
        g.measureText(line + token).width > width &&
        !"，。：、；！？）”》.,?!".includes(token)
      ) {
        lines.push(line.trim());
        line = "";
      }
      line += token;
    }
    if (line.trim()) lines.push(line.trim());
    if (lines.length > 1 && Array.from(lines.at(-1)).length === 1 && lines.at(-2).length >= 4) {
      const last = Array.from(lines.at(-2));
      lines[lines.length - 1] = last.splice(-2).join("") + lines.at(-1);
      lines[lines.length - 2] = last.join("");
    }
    return lines;
  }
  function draw(canvas, ch, mode, inputFrame) {
    const g = canvas.getContext("2d", { alpha: false });
    const dark = mode === "ambient",
      c = palettes[mode],
      tm = ch.time[mode];
    const frame = clamp(Math.floor(inputFrame), 0, tm.frames - 1);
    const i = tm.cues.findIndex((k) => frame < k.end);
    const cue = tm.cues[i],
      pt = ch.points[i],
      v = pt.visual,
      t = frame / tm.fps,
      age = (frame - cue.start) / tm.fps;
    const fraction = (frame - cue.start) / (cue.end - cue.start);
    const settle =
      frame < cue.land
        ? 0.67 * clamp((frame - cue.start) / (cue.land - cue.start))
        : 0.67 + 0.33 * clamp((frame - cue.land) / (cue.end - cue.land));
    const arrival = Math.exp(-Math.max(0, frame - cue.land) / (tm.fps * 0.42)) * (frame >= cue.land);
    const edge = i === 0 ? 1 : smooth(age / 0.46);
    let bass = 0;
    if (tm.hits.length) {
      let a = 0,
        b = tm.hits.length;
      while (a < b) {
        const m = (a + b) >> 1;
        if (tm.hits[m][0] <= frame) a = m + 1;
        else b = m;
      }
      if (a) bass = tm.hits[a - 1][1] * Math.exp(-(frame - tm.hits[a - 1][0]) / (tm.fps * 0.21));
    } else bass = 0.22 + 0.13 * Math.cos(t * 3.2);
    g.setTransform(canvas.width / 1600, 0, 0, canvas.height / 900, 0, 0);
    g.globalAlpha = 1;
    g.lineCap = "round";
    g.lineJoin = "round";
    function pass(op, fn) {
      g.save();
      g.globalAlpha *= clamp(op);
      fn();
      g.restore();
    }
    function line(x, y, X, Y, color, w = 2, op = 1) {
      pass(op, () => {
        g.beginPath();
        g.moveTo(x, y);
        g.lineTo(X, Y);
        g.strokeStyle = color;
        g.lineWidth = w;
        g.stroke();
      });
    }
    function circle(x, y, r, color, w = 0, op = 1, start = 0, end = TAU) {
      pass(op, () => {
        g.beginPath();
        g.arc(x, y, Math.max(0, r), start, end);
        if (w) {
          g.strokeStyle = color;
          g.lineWidth = w;
          g.stroke();
        } else {
          g.fillStyle = color;
          g.fill();
        }
      });
    }
    function glow(x, y, r, color, op) {
      pass(op, () => {
        const h = g.createRadialGradient(x, y, 0, x, y, r);
        h.addColorStop(0, color);
        h.addColorStop(1, color + "00");
        g.fillStyle = h;
        g.fillRect(x - r, y - r, 2 * r, 2 * r);
      });
    }
    function label(str, x, y, size, color, weight = 600, align = "center", maxWidth = 1450, op = 1) {
      pass(op, () => {
        g.textAlign = align;
        g.textBaseline = "middle";
        g.font = weight + " " + size + "px " + font;
        g.fillStyle = color;
        g.fillText(String(str), x, y, maxWidth);
      });
    }
    function arrow(x, y, a, color, l = 16) {
      for (const s of [-1, 1])
        line(x, y, x - l * Math.cos(a + s * 0.53), y - l * Math.sin(a + s * 0.53), color, 3.3);
    }
    function badge(x, y, n, color, fill) {
      glow(x, y, 76, color, 0.075 + fill * 0.12);
      circle(x, y, 36, c.deep);
      circle(x, y, 36, color, 2, 0.46 + 0.54 * fill);
      circle(x, y, 43 + 4 * fill, color, 1.7, 0.2 + 0.15 * fill);
      label(two(n), x, y, 28, color, 700);
    }
    function node(x, y, s, sz = 34, max = 230, color = c.ink) {
      label(s, x, y, sz, color, 650, "center", max);
    }
    function paths() {
      const bg = g.createLinearGradient(0, 0, 1580, 860);
      bg.addColorStop(0, c.bg);
      bg.addColorStop(1, c.bg2);
      g.fillStyle = bg;
      g.fillRect(0, 0, 1600, 900);
      glow(1140 + 40 * Math.sin(t * 0.3), 420, 620, c.accent, (dark ? 0.075 : 0.043) + bass * 0.022);
      glow(1270, 65, 650, c.gold, dark ? 0.045 : 0.042);
      pass(dark ? 0.15 : 0.1, () => {
        for (let j = 0; j < 18; j++) {
          g.beginPath();
          g.moveTo(-30, 745 + j * 7);
          g.bezierCurveTo(
            270,
            640 + j * 12 + 40 * Math.sin(0.35 * t + j * 0.085),
            635,
            1088 - j * 9,
            1020,
            759 + j * 10,
          );
          g.bezierCurveTo(
            1290,
            560 + j * 13 + 40 * Math.cos(t * 0.37),
            1360,
            918 - j * 7,
            1630,
            560 + j * 9,
          );
          g.strokeStyle = c.accent;
          g.lineWidth = 0.9;
          g.stroke();
        }
      });
      for (let j = 1; j <= 76; j++) {
        const x = 690 + ((j * 193.71 + t * ((j % 7) + 1)) % 880),
          y = 136 + ((j * 61.417 + Math.cos(j + t * 0.27) * 11) % 585);
        circle(
          x,
          y,
          0.9 + (j % 3) * 0.31,
          j % 4 ? c.dim : c.gold,
          0,
          0.14 + 0.13 * Math.sin(t * 0.84 + j),
        );
      }
      const sweep = t * 0.09;
      [257, 312].forEach((r, k) => {
        circle(1110, 448, r, c.dim, 1, dark ? 0.135 : 0.145);
        circle(1110, 448, r, c.accent, 1.35, 0.31, sweep + k * PI, sweep + k * PI + 0.29);
        circle(
          1110 + Math.cos(sweep + k * PI) * r,
          448 + Math.sin(sweep + k * PI) * r,
          3.4,
          c.accent,
          0,
          0.64,
        );
      });
      for (let k = 0; k < 60; k++) {
        const a = (k * TAU) / 60,
          x = Math.cos(a),
          y = Math.sin(a),
          r = k % 5 ? 318 : 325;
        line(1110 + x * 315, 448 + y * 315, 1110 + x * r, 448 + y * r, c.dim, k % 5 ? 1 : 1.5, 0.26);
      }
    }
    function flow(timeline) {
      const n = v.labels.length,
        start = 110,
        span = 780 / (n - 1);
      const py = (j) => (timeline ? 305 : 289 + 56 * Math.sin(j * PI * 0.84));
      const phase = smooth((settle - 0.04) / 0.7);
      v.labels.forEach((s, j) => {
        const x = start + j * span,
          y = py(j);
        if (j < n - 1) {
          const Y = py(j + 1),
            next = x + span,
            a = Math.atan2(Y - y, span);
          line(x, y, next, Y, c.dim, 3, 0.53);
          const done = clamp(phase * (n - 1) - j);
          line(x, y, x + span * done, lerp(y, Y, done), c.accent, 5);
          arrow(next - Math.cos(a) * 51, Y - Math.sin(a) * 51, a, c.accent, 16);
        }
      });
      const k = phase * (n - 1),
        j = Math.min(n - 2, Math.floor(k));
      const xx = start + k * span,
        yy = lerp(py(j), py(j + 1), k - j);
      glow(xx, yy, 58, c.gold, 0.43);
      circle(xx, yy, 9, c.gold);
      v.labels.forEach((s, j) => {
        const x = start + j * span,
          y = py(j),
          pulse = smooth((k - j + 0.35) * 2.8);
        if (timeline) {
          const h = j % 2 ? 1 : -1;
          line(x, y, x, y + 92 * h, c.dim, 2, 0.8);
          circle(x, y, 17, c.deep);
          circle(x, y, 14, pulse > 0.5 ? c.gold : c.accent, 4);
          node(x, y + 134 * h, s, 39, Math.min(262, span * 1.56));
          label(two(j + 1), x, y - 59 * h, 25, c.dim, 600);
        } else {
          badge(x, y, j + 1, pulse > 0.5 ? c.accent : c.dim, pulse);
          node(x, y + (j % 2 ? 100 : -100), s, 38, Math.min(254, span * 1.7));
        }
      });
    }
    function cycle() {
      const n = v.labels.length,
        r = 199,
        h = 500,
        k = 300;
      for (let j = 0; j < n; j++) {
        const a = -PI / 2 + (TAU * j) / n,
          b = a + TAU / n;
        circle(h, k, r, c.dim, 3, 0.53, a + 0.24, b - 0.24);
        const mark = clamp((settle * n) / 0.81 - j);
        if (mark > 0) circle(h, k, r, c.accent, 5, 0.94, a + 0.22, lerp(a + 0.22, b - 0.24, mark));
        arrow(h + r * Math.cos(b - 0.24), k + r * Math.sin(b - 0.24), b - 0.24 + PI / 2, c.accent);
        const x = h + Math.cos(a) * r,
          y = k + Math.sin(a) * r;
        badge(x, y, j + 1, mark > 0.2 ? c.accent : c.dim, mark);
        const left = Math.cos(a) < -0.4,
          right = Math.cos(a) > 0.4;
        node(
          x + (left ? -140 : right ? 140 : 0),
          y + (left || right ? 0 : Math.sin(a) * 76),
          v.labels[j],
          34,
          226,
        );
      }
      const a = (TAU * settle) / 0.82 - PI / 2;
      glow(h + Math.cos(a) * r, k + Math.sin(a) * r, 51, c.gold, 0.45);
      circle(h + Math.cos(a) * r, k + Math.sin(a) * r, 8, c.gold);
      circle(h, k, 79 + bass * 8, c.gold, 2, 0.5, 0, TAU * 0.81);
      circle(h, k, 51, c.gold, 3, 0.9, PI * 0.9, PI * 2.44);
      circle(h, k, 9, c.gold);
    }
    function network(fork) {
      const labels = v.labels,
        n = labels.length - 1,
        ox = fork ? 184 : 500,
        oy = 300;
      for (let j = 0; j < n; j++) {
        const a = -PI / 2 + (j * TAU) / n;
        const x = fork ? 785 : ox + Math.cos(a) * 326,
          y = fork ? 95 + (j * 410) / (n - 1) : oy + Math.sin(a) * 230;
        const mid = fork ? 453 : (x + ox) * 0.5;
        g.beginPath();
        g.moveTo(ox, oy);
        g.bezierCurveTo(mid, oy, mid, y, x, y);
        g.lineWidth = 3;
        g.strokeStyle = c.dim;
        pass(0.54, () => g.stroke());
        const u = clamp((settle * 1.18 - 0.09 * j) / 0.59);
        const h = (a, b, c, d) =>
          a * (1 - u) ** 3 + 3 * b * u * (1 - u) ** 2 + 3 * c * u * u * (1 - u) + d * u ** 3;
        const X = h(ox, mid, mid, x),
          Y = h(oy, oy, y, y);
        glow(X, Y, 49, c.gold, 0.6);
        circle(X, Y, 9, c.gold);
        if (fork) {
          line(x - 171, y, x - 145, y, c.accent, 2.8);
          arrow(x - 145, y, 0, c.accent);
        }
        pass(0.76 + 0.24 * u, () => {
          g.fillStyle = c.deep;
          g.beginPath();
          g.roundRect(x - 140, y - 45, 280, 90, 45);
          g.fill();
          g.lineWidth = 2.6;
          g.strokeStyle = u > 0.7 ? c.accent : c.dim;
          g.stroke();
          node(x, y, labels[j + 1], 36, 239);
        });
      }
      circle(ox, oy, 127 + bass * 6, c.accent, 2, 0.35);
      circle(ox, oy, 106, c.deep);
      circle(ox, oy, 106, c.accent, 2.5);
      node(ox, oy, labels[0], 40, 186, c.accent);
    }
    function bars() {
      const n = v.labels.length,
        gap = Math.min(123, 463 / n),
        maximum = Math.max(...v.values);
      const x = 266,
        extent = 496;
      const base = 310 - (n - 1) * gap * 0.5;
      for (let j = 0; j < 5; j++) {
        const k = x + (j * extent) / 4;
        line(k, base - 58, k, base + gap * (n - 1) + 58, c.dim, 1.5, j ? 0.26 : 0.78);
      }
      v.labels.forEach((s, j) => {
        const y = base + gap * j,
          length = (extent * v.values[j]) / maximum;
        const pct = smooth((settle - 0.055 * j) / 0.48),
          color = j % 2 ? c.gold : c.accent;
        label(s, x - 30, y, 34, c.ink, 620, "right", 224);
        line(x + 10, y, x + extent, y, c.dim, 17, 0.17);
        if (length > 0) {
          g.fillStyle = color;
          g.beginPath();
          g.roundRect(x, y - 16, length * pct, 32, 10);
          g.fill();
        }
        circle(x + length * pct, y, 7, length > 0 ? c.deep : color);
        label(v.values[j] + " " + v.unit, 806, y, 35, color, 700, "left", 180, 0.52 + 0.48 * pct);
      });
    }
    function contrast() {
      line(500, 95, 500, 520, c.dim, 2, 0.36);
      v.labels.forEach((s, j) => {
        const x = 251 + j * 498,
          y = 231,
          color = j ? c.gold : c.accent;
        const u = smooth((settle - j * 0.14) / 0.55);
        circle(x, y, 152, c.dim, 2, 0.28);
        circle(x, y, 149, color, 6, 0.95, -PI / 2, -PI / 2 + u * TAU);
        glow(x, y, 154, color, 0.1);
        circle(x, y, 124, color, 1.2, 0.47);
        node(x, y, s, 43, 229, color);
        node(x, 449, v.notes[j], 37, 435);
      });
    }
    function stage() {
      for (const a of v.actors) {
        const color = c[a.color || "accent"];
        const start = a.start ?? 0,
          end = a.end ?? 0.78;
        const prog = clamp((settle - start) / (end - start));
        const move = smooth(a.loop ? (1 - Math.cos(prog * TAU)) / 2 : prog);
        const x = a.x + (a.dx || 0) * move,
          y = a.y + (a.dy || 0) * move;
        const alpha = a.dx || a.dy || a.start == null ? 1 : smooth(prog * 2);
        pass(alpha * (a.opacity ?? 1), () => {
          const w = a.w ?? 90,
            h = a.h ?? 58,
            r = a.r ?? 18,
            sw = a.stroke ?? 3;
          if (a.shape === "circle" || a.shape === "ring")
            circle(x, y, r, color, a.shape === "ring" ? sw : 0);
          else if (a.shape === "text")
            label(a.text, x, y, a.size || 32, color, 650, "center", a.w || 650);
          else if (a.shape === "rect") {
            g.fillStyle = color;
            g.fillRect(x, y, w, h);
          } else if (a.shape === "path") {
            g.translate(x, y);
            const path = new Path2D(a.d);
            if (a.fill) {
              g.fillStyle = color;
              g.fill(path);
            } else {
              g.strokeStyle = color;
              g.lineWidth = sw;
              g.stroke(path);
            }
          } else {
            line(x, y, x + w, y + h, color, sw);
            if (a.shape === "arrow") arrow(x + w, y + h, Math.atan2(h, w), color, 19);
          }
        });
      }
    }
    paths();
    // The semantic diagram and the text have separate fixed safe areas.
    pass(0.35 + 0.65 * edge, () => {
      g.translate(658 + 19 * (1 - edge), 173);
      g.scale(0.904, 0.904);
      const actions = {
        bars,
        cycle,
        flow: () => flow(false),
        timeline: () => flow(true),
        network: () => network(false),
        fork: () => network(true),
        contrast,
        stage,
      };
      actions[v.kind]();
    });
    if (arrival > 0.02) circle(1110, 448, 250 + 105 * (1 - arrival), c.accent, 1.8, 0.38 * arrival);
    // Chapter and position.
    for (let k = 0; k < 3; k++) {
      const x = 91 + k * 10,
        y = 76 - k * 5;
      line(x, y + 18, x + 12, y - 5, k === 1 ? c.gold : c.accent, 4.5);
    }
    label("FINALS  STUDIO", 147, 80, 22, c.accent, 730, "left", 186);
    line(354, 64, 354, 97, c.dim, 1.25, 0.56);
    label(ch.title, 378, 80, 25, c.ink, 530, "left", 881);
    label(two(i + 1), 1420, 80, 34, c.ink, 670, "right");
    label("/  " + two(ch.points.length), 1442, 80, 24, c.dim, 520, "left", 81);
    line(90, 124, 1510, 124, c.dim, 1.3, 0.27);
    // Headlines and captions remain still while the mechanism plays.
    pass(0.35 + 0.65 * edge, () => {
      const x = 94,
        move = (1 - edge) * 18;
      label(
        (dark ? "氛围版" : "章节版") + "     /     " + two(ch.order) + "." + two(i + 1),
        x,
        245 + move,
        25,
        c.accent,
        650,
        "left",
      );
      let fs = 63,
        headline;
      do {
        g.font = "730 " + fs + "px " + font;
        headline = splitLines(g, pt.title, 516);
        if (headline.length <= 2 || fs <= 44) break;
        fs -= 2;
      } while (true);
      const top = 319 + move,
        step = fs * 1.26;
      headline.forEach((s, k) => label(s, x, top + k * step, fs, c.ink, 730, "left", 538));
      const rule = top + (headline.length - 1) * step + 68;
      line(x, rule, x + 68 + 12 * bass, rule, c.gold, 4.6);
      g.font = "500 35px " + font;
      const copy = splitLines(g, pt.caption, 504);
      copy.forEach((s, k) => label(s, x, rule + 63 + k * 54, 35, c.ink, 500, "left", 528, 0.97));
    });
    // Small chapter trace. Avoid an audio visualizer when no source was supplied.
    const x0 = 94,
      x1 = 1506,
      w = x1 - x0;
    for (let j = 0; j < tm.cues.length; j++) {
      const part = tm.cues[j],
        start = x0 + (w * part.start) / tm.frames,
        end = x0 + (w * part.end) / tm.frames;
      const gap = Math.min(7, (end - start) * 0.12);
      line(start, 824, end - gap, 824, c.dim, 4, 0.27);
      if (frame >= part.start)
        line(
          start,
          824,
          lerp(start, end - gap, clamp((frame - part.start + 1) / (part.end - part.start))),
          824,
          c.accent,
          4,
        );
    }
    if (!dark) {
      const spoken = pt.voice || pt.core;
      g.font = "500 26px " + font;
      const chunks = splitLines(g, spoken, 1330);
      label(
        chunks[Math.min(Math.floor(fraction * chunks.length), chunks.length - 1)],
        800,
        766,
        26,
        c.dim,
        500,
        "center",
        1390,
      );
    } else {
      for (let j = 0; j < 17; j++) {
        const y = 753,
          h = (4 + Math.cos(j * 1.42 + t * 2.1) * 2.2) * (1 + bass * 2.1);
        line(96 + j * 8, y - h, 96 + j * 8, y + h, c.accent, 3, 0.72);
      }
    }
    return i;
  }
  window.FinalsMotion = Object.freeze({ draw });
})();
