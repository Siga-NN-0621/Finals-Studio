/* The player works on file://, with no service worker, server or remote requests. */
(() => {
  "use strict";
  const el = (id) => document.getElementById(id);
  const data = JSON.parse(el("course-data").textContent),
    courses = data.courses;
  const player = el("film"),
    audio = new Audio(),
    two = (n) => String(n).padStart(2, "0");
  const clock = (s) => Math.floor(s / 60) + ":" + two(Math.floor(s % 60));
  const icons = {
    play: "M7 4 20 12 7 20Z",
    pause: "M8 5V19M16 5V19",
    prev: "M5 5V19M19 5 8 12 19 19Z",
    next: "M19 5V19M5 5 16 12 5 19Z",
    full: "M9 4H4V9M15 4H20V9M20 15V20H15M9 20H4V15",
    volume: "M3 9H7L12 5V19L7 15H3ZM16 9Q19 12 16 15M19 6Q25 12 19 18",
    off: "M3 9H7L12 5V19L7 15H3ZM16 9 22 15M16 15 22 9",
  };
  function icon(id, key, name) {
    const head = el(id);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    for (const [k, v] of Object.entries({
      d: icons[key],
      fill: key === "play" ? "currentColor" : "none",
      stroke: "currentColor",
      "stroke-width": key === "pause" ? 3 : 1.9,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    }))
      path.setAttribute(k, v);
    svg.append(path);
    head.replaceChildren(svg);
    head.title = name;
    head.setAttribute("aria-label", name);
  }
  function add(parent, tag, txt, cls = "") {
    const node = document.createElement(tag);
    node.textContent = txt;
    node.className = cls;
    parent.append(node);
    return node;
  }
  function button(parent, label, fn, cls = "") {
    const b = add(parent, "button", label, cls);
    b.onclick = fn;
    return b;
  }
  function pressed(b, on) {
    b.setAttribute("aria-pressed", String(on));
  }
  function link(parent, title, url) {
    const a = add(parent, "a", title);
    a.href = url;
    return a;
  }
  const key = "finals-studio.v1." + data.uid;
  let memo = { marks: {}, last: null };
  try {
    const old = JSON.parse(localStorage.getItem(key));
    if (old && old.marks && typeof old.marks === "object") memo = old;
  } catch (_) {}
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(memo));
    } catch (_) {}
  }
  let ci = 0,
    hi = 0,
    mode = data.initial || "lesson",
    course,
    ch,
    tm,
    at = 0,
    step = -1,
    track = "",
    issue = false;
  let playing = false,
    anchor = 0,
    base = 0,
    job = 0,
    tab = "note",
    pass = 0,
    savedSecond = -1;
  let pool = [],
    qIndex = 0,
    redo = false;
  const starting = memo.last;
  function noteIssue(s) {
    el("issue").hidden = !s;
    el("issue").textContent = s;
  }
  function remember() {
    memo.last = { ci, hi, mode, at };
    save();
    el("resume").hidden = true;
  }
  function moveClock() {
    base = at;
    anchor = performance.now();
  }
  function stop(rememberIt = true) {
    playing = false;
    pass++;
    audio.pause();
    cancelAnimationFrame(job);
    icon("play", "play", at >= tm.frames - 1 ? "重新播放" : "播放");
    if (rememberIt) remember();
  }
  function volume() {
    const left = (tm.frames - at) / tm.fps;
    audio.volume =
      mode === "ambient" ? Math.min(0.92, Math.max(0, left / 0.72), 0.65 + (at / tm.fps) * 2) : 1;
  }
  function tick(t) {
    if (!playing) return;
    let frame;
    if (track && !issue) {
      frame = Math.floor(audio.currentTime * tm.fps);
      if (audio.ended) frame = tm.frames;
    } else frame = Math.floor(base + ((t - anchor) / 1000) * tm.fps * Number(el("speed").value));
    paint(Math.max(0, Math.min(frame, tm.frames - 1)));
    if (track) volume();
    if (Math.floor(at / tm.fps / 4) !== savedSecond) {
      savedSecond = Math.floor(at / tm.fps / 4);
      remember();
    }
    if (frame >= tm.frames - 1) {
      stop();
      return;
    }
    job = requestAnimationFrame(tick);
  }
  async function play() {
    if (playing) {
      stop();
      return;
    }
    if (at >= tm.frames - 1) seek(0);
    const token = ++pass;
    playing = true;
    icon("play", "pause", "暂停");
    if (track && !issue) {
      try {
        audio.currentTime = at / tm.fps;
        volume();
        audio.playbackRate = Number(el("speed").value);
        await audio.play();
      } catch (_) {
        if (token !== pass) return;
        issue = true;
        audio.pause();
        noteIssue("此浏览器无法播放本地音轨，已切换为静音动画。可以尝试用系统浏览器打开。");
      }
    }
    if (token !== pass || !playing) return;
    moveClock();
    job = requestAnimationFrame(tick);
  }
  function paint(frame) {
    at = frame;
    const current = FinalsMotion.draw(player, ch, mode, frame);
    el("scrub").value = frame;
    el("elapsed").textContent = clock((frame === tm.frames - 1 ? tm.frames : frame) / tm.fps);
    if (step !== current) {
      step = current;
      const p = ch.points[step];
      player.setAttribute("aria-label", p.title + "。" + p.caption);
      el("shortLine").textContent = p.caption;
      if (tab === "note") renderStudy();
    }
  }
  function seek(frame) {
    const f = Math.max(0, Math.min(Math.floor(frame), tm.frames - 1));
    paint(f);
    moveClock();
    if (track && !issue) {
      audio.currentTime = f / tm.fps;
      volume();
    }
  }
  function jump(index) {
    if (index >= 0 && index < tm.cues.length) seek(tm.cues[index].start);
    else if (index < 0) seek(0);
    else if (hi + 1 < course.chapters.length) load(ci, hi + 1, mode);
    else {
      stop();
      seek(tm.frames - 1);
    }
    remember();
  }
  function setTab(next) {
    tab = next;
    if (tab === "test" || tab === "outline") stop(false);
    if (tab === "test") {
      redo = false;
      updatePool();
    }
    renderStudy();
  }
  function showNote(parent, p) {
    add(parent, "p", p.core, "claim");
    p.detail.forEach((s) => add(parent, "p", s));
    add(parent, "p", "易错提醒　" + p.trap, "mistake");
    add(parent, "p", p.source, "source");
  }
  function renderStudy() {
    for (const id of ["note", "outline", "test"]) pressed(el(id), tab === id);
    const body = el("body");
    body.replaceChildren();
    if (tab === "note") {
      const p = ch.points[step];
      add(body, "p", p.level + "　" + two(ch.order) + "." + two(step + 1), "cue");
      add(body, "h2", p.title);
      showNote(body, p);
      const steps = add(body, "div", "", "flex");
      steps.id = "steps";
      ch.points.forEach((item, i) => {
        const b = button(steps, two(i + 1) + "  " + item.title, () => {
          jump(i);
          el("watch").scrollIntoView({ block: "nearest" });
        });
        pressed(b, i === step);
      });
    } else if (tab === "outline") {
      add(body, "p", ch.focus, "claim");
      ch.points.forEach((p, i) => {
        const detail = add(body, "details", "");
        add(detail, "summary", two(i + 1) + "　" + p.title);
        detail.open = i === step;
        showNote(detail, p);
        button(
          detail,
          "回看这一步",
          () => {
            setTab("note");
            jump(i);
            el("watch").scrollIntoView({ block: "nearest" });
          },
          "pill",
        );
      });
    } else renderQuiz(body);
    setScore();
  }
  function exercises() {
    return [
      ...ch.points.map((p, i) => ({
        prompt: p.prompt,
        answer: p.recall || [p.core, ...p.detail].join(" "),
        kind: "回忆",
        source: p.source,
        point: i,
      })),
      ...ch.questions.map((q) => ({ ...q, point: ch.points.findIndex((p) => p.id === q.points[0]) })),
    ].map((q, i) => ({ ...q, key: [ci, hi, i].join(".") }));
  }
  function setScore() {
    const qs = exercises(),
      n = qs.filter((q) => memo.marks[q.key] === "yes").length;
    el("score").textContent = "已掌握 " + n + " / " + qs.length;
  }
  function updatePool() {
    pool = exercises().filter((q) => !redo || memo.marks[q.key] === "again");
    qIndex = 0;
  }
  function renderQuiz(body) {
    const box = add(body, "section", "");
    box.id = "quiz";
    const nav = add(box, "div", "", "flex between");
    const n = exercises().filter((q) => memo.marks[q.key] === "again").length;
    add(nav, "span", pool.length ? qIndex + 1 + " / " + pool.length : "本章已清空待练题目", "cue");
    button(
      nav,
      redo ? "看全部" : "只看再练  " + n,
      () => {
        redo = !redo;
        updatePool();
        renderStudy();
      },
      "pill",
    );
    if (!pool.length) return;
    const q = pool[qIndex],
      selected = new Set();
    add(box, "p", q.kind + (q.kind === "回忆" ? "" : "　自编练习"), "source");
    add(box, "p", q.prompt, "claim");
    const buttons = [];
    if (q.choices) {
      const opts = add(box, "div", "", "options");
      q.choices.forEach((s, i) => {
        const letter = String.fromCharCode(65 + i);
        const b = button(opts, letter + ".  " + s, () => {
          if (selected.has(letter)) selected.delete(letter);
          else {
            if (q.correct.length === 1) selected.clear();
            selected.add(letter);
          }
          buttons.forEach((t, j) => pressed(t, selected.has(String.fromCharCode(65 + j))));
        });
        pressed(b, false);
        buttons.push(b);
      });
    }
    const reveal = button(
      box,
      "核对答案",
      () => {
        answer.hidden = false;
        reveal.hidden = true;
        if (q.choices) {
          buttons.forEach((b) => (b.disabled = true));
          const ok = q.correct.length === selected.size && q.correct.every((x) => selected.has(x));
          result.textContent =
            (selected.size ? (ok ? "答对了。" : "再看一遍。") : "") +
            "正确选项　" +
            q.correct.join("、");
        }
      },
      "primary",
    );
    const answer = add(box, "div", "", "response");
    answer.hidden = true;
    const result = add(answer, "h3", "参考答案");
    add(answer, "p", q.answer);
    (q.criteria || []).forEach((s, i) => add(answer, "p", i + 1 + ". " + s, "muted"));
    add(answer, "p", q.source, "source");
    const marks = add(answer, "div", "", "flex");
    const mark = (v) => {
      memo.marks[q.key] = v;
      save();
      if (redo && v === "yes") {
        pool.splice(qIndex, 1);
        if (qIndex >= pool.length) qIndex = 0;
      } else qIndex = (qIndex + 1) % pool.length;
      renderStudy();
    };
    button(marks, "已掌握", () => mark("yes"), "primary");
    button(marks, "再练", () => mark("again"), "pill");
    button(marks, "回看动画", () => {
      setTab("note");
      jump(Math.max(0, q.point));
      el("watch").scrollIntoView({ block: "nearest" });
    });
    const foot = add(box, "div", "", "flex");
    button(foot, "上一题", () => {
      qIndex = (qIndex + pool.length - 1) % pool.length;
      renderStudy();
    });
    button(foot, "下一题", () => {
      qIndex = (qIndex + 1) % pool.length;
      renderStudy();
    });
    button(foot, "随机一题", () => {
      qIndex = (qIndex + 1 + Math.floor(Math.random() * Math.max(1, pool.length - 1))) % pool.length;
      renderStudy();
    });
  }
  function directory() {
    const list = el("chapters");
    list.replaceChildren();
    const query = el("search").value.trim().toLocaleLowerCase();
    const matched = (x) =>
      String(x || "")
        .toLocaleLowerCase()
        .includes(query);
    let n = 0;
    courses.forEach((c, k) => {
      if (!query && k !== ci) return;
      c.chapters.forEach((h, j) => {
        const pi = h.points.findIndex((p) =>
          [p.title, p.core, p.trap, p.prompt, p.caption, ...p.detail].some(matched),
        );
        const qi = h.questions.findIndex((q) =>
          [q.prompt, q.answer, ...q.criteria, ...(q.choices || [])].some(matched),
        );
        if (query && pi < 0 && qi < 0 && ![h.title, h.focus, c.title].some(matched)) return;
        n++;
        const b = button(
          list,
          "",
          () => {
            load(k, j, mode);
            if (query && pi >= 0) jump(pi);
            else if (query && qi >= 0) {
              setTab("test");
              qIndex = ch.points.length + qi;
              renderStudy();
              el("study").scrollIntoView({ block: "nearest" });
              return;
            }
            el("watch").scrollIntoView({ block: "nearest" });
          },
          "entry",
        );
        b.setAttribute("aria-current", String(k === ci && j === hi));
        const t = h.time[mode];
        add(
          b,
          "span",
          (query && courses.length > 1 ? c.title + "   " : "") +
            two(h.order) +
            "    /    " +
            clock(t.frames / t.fps) +
            "   ·   " +
            h.points.length +
            " 节",
          "eyebrow",
        );
        add(b, "span", h.title, "chapName");
        add(
          b,
          "span",
          query && pi >= 0
            ? "命中　" + h.points[pi].title
            : query && qi >= 0
              ? "命中　" + h.questions[qi].kind
              : h.points.map((p) => p.title).join("　"),
          "tags",
        );
      });
    });
    el("count").textContent = n + " 章";
    if (!n) add(list, "p", "没有匹配的章节，试试更短的词。", "muted");
  }
  function load(courseIndex, chapterIndex, edition, frame = 0) {
    if (tm) stop(false);
    ci = courseIndex;
    hi = chapterIndex;
    mode = edition;
    course = courses[ci];
    ch = course.chapters[hi];
    tm = ch.time[mode];
    track = tm.track || "";
    issue = false;
    noteIssue("");
    audio.pause();
    audio.removeAttribute("src");
    if (track) audio.src = "data:audio/mpeg;base64," + data.tracks[track];
    audio.preload = "auto";
    audio.load();
    el("mute").hidden = !track;
    el("soundNote").textContent = track
      ? mode === "ambient"
        ? "配乐卡点"
        : "配有旁白"
      : mode === "ambient"
        ? "无声氛围版"
        : "字幕讲解";
    el("pick").value = String(ci);
    el("title").textContent = course.title;
    el("summary").textContent =
      course.chapters.length +
      " 章　" +
      course.chapters.reduce((s, h) => s + h.points.length, 0) +
      " 个要点　" +
      course.policy;
    el("current").textContent = two(ch.order) + "　" + ch.title;
    el("movie").hidden = !tm.movie;
    if (tm.movie) el("movie").href = tm.movie;
    el("scope").textContent = course.policy + "。" + course.note;
    el("limitations").textContent = course.issues.join("　");
    el("resources").replaceChildren();
    el("resources").hidden = !course.books?.length;
    for (const doc of course.books || []) link(el("resources"), doc.title, doc.file);
    el("editions").hidden = !!data.fixed;
    el("total").textContent = " / " + clock(tm.frames / tm.fps);
    el("scrub").max = tm.frames - 1;
    pressed(el("lesson"), mode === "lesson");
    pressed(el("ambient"), mode === "ambient");
    step = -1;
    tab = "note";
    savedSecond = -1;
    directory();
    paint(Math.min(frame, tm.frames - 1));
    icon("play", "play", "播放");
  }
  function switchMode(to) {
    if (mode === to) return;
    const pos = step;
    load(ci, hi, to);
    jump(pos);
  }
  async function fullscreen() {
    const t = el("theatre");
    if (document.fullscreenElement) {
      await document.exitFullscreen();
      return;
    }
    if (t.classList.contains("expanded")) {
      t.classList.remove("expanded");
      return;
    }
    try {
      await t.requestFullscreen();
    } catch (_) {
      t.classList.add("expanded");
    }
  }
  icon("prev", "prev", "上一知识点");
  icon("next", "next", "下一知识点");
  icon("mute", "volume", "静音");
  icon("full", "full", "全屏");
  el("pick").hidden = courses.length === 1;
  courses.forEach((c, k) => {
    add(el("pick"), "option", c.title).value = k;
  });
  el("pick").onchange = () => {
    el("search").value = "";
    load(Number(el("pick").value), 0, mode);
  };
  el("play").onclick = player.onclick = play;
  el("prev").onclick = () => jump(step - 1);
  el("next").onclick = () => jump(step + 1);
  el("full").onclick = fullscreen;
  el("mute").onclick = () => {
    audio.muted = !audio.muted;
    icon("mute", audio.muted ? "off" : "volume", audio.muted ? "开启声音" : "静音");
  };
  el("speed").onchange = () => {
    moveClock();
    audio.playbackRate = Number(el("speed").value);
  };
  el("scrub").oninput = () => {
    seek(Number(el("scrub").value));
    remember();
  };
  el("search").oninput = directory;
  el("tips").onclick = () => {
    stop(false);
    el("help").showModal();
  };
  el("moveNav").onclick = () => el("nav").scrollIntoView({ block: "start" });
  for (const id of ["note", "outline", "test"]) el(id).onclick = () => setTab(id);
  for (const id of ["lesson", "ambient"]) el(id).onclick = () => switchMode(id);
  el("revision").textContent = "Finals Studio  /  " + data.version;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") el("theatre").classList.remove("expanded");
    if (
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      el("help").open ||
      ["INPUT", "TEXTAREA", "SELECT", "BUTTON", "SUMMARY", "A"].includes(e.target.tagName)
    )
      return;
    if (e.key === " ") {
      e.preventDefault();
      play();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      jump(step - 1);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      jump(step + 1);
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && playing) stop();
  });
  load(0, 0, mode);
  if (
    starting &&
    courses[starting.ci]?.chapters[starting.hi]?.time[starting.mode] &&
    Number.isInteger(starting.at) &&
    starting.at >= 0
  ) {
    el("resume").hidden = false;
    el("resume").onclick = () => {
      load(starting.ci, starting.hi, starting.mode, starting.at);
      el("resume").hidden = true;
    };
  }
})();
