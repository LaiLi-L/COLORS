"use strict";
// Both scenes use the same simulation clock. Switching prompts keeps the frame.
const $ = id => document.getElementById(id);
const mediaBase = document.currentScript.dataset.media || "";
const { scenes, hues, hz } = CUBES;
const inHome = document.currentScript.dataset.start === "visible";
const observeReplay = inHome && "IntersectionObserver" in window;
const tr = (en, zh) => document.documentElement.lang.startsWith("zh") ? zh : en;
const colorName = c => tr(c[0].toUpperCase() + c.slice(1), hues[c] + "色");
const panels = ["A", "B"].map(letter => {
  const el = $("panel").content.firstElementChild.cloneNode(true);
  el.querySelector(".letter").textContent = letter;
  $("stage").append(el);
  return el;
});
const videos = panels.map(p => p.querySelector("video"));
const palette = {red:"red", green:"green", blue:"sky", orange:"orange", yellow:"yellow", purple:"purple"};
let index = 0, swap = false, input = false, targets, pair;
let playing = false, frame = 0, generation = 0, fallback = false;
let loaded = !observeReplay;

function chooseDefault() {
  const {main, swap:other} = scenes[index];
  const first = main.findIndex(r => r.color === other.color);
  targets = [first, (first + 1) % 3];
}
function button(text, action) {
  const el = document.createElement("button");
  el.textContent = text;
  el.onclick = action;
  return el;
}
function formatTime(n) { return (n / hz).toFixed(2); }
function drawTime(k) {
  frame = Math.max(0, Math.min(200, k));
  $("seek").value = frame;
  if (inHome) $("seek").style.setProperty("--played", frame / 2 + "%");
  $("time").textContent = formatTime(frame) + " / 10.00 s";
  for (const p of panels) {
    const entries = Array.from(p.querySelectorAll(".events button"));
    const last = entries.filter(b => Number(b.dataset.frame) <= frame).pop();
    entries.forEach(b => b.classList.toggle("active", last === b));
  }
}
function labelPlay() {
  const label = playing ? tr("Pause", "暂停") : frame === 200 ? tr("Replay", "再看") : tr("Play", "播放");
  $("play").textContent = label;
  $("play").setAttribute("aria-label", label);
}
function pause() {
  generation++;
  playing = false;
  for (const v of videos) v.pause();
  labelPlay();
}
function seek(k) {
  drawTime(k);
  pause();
  if (!loaded) loadPair();
  for (const v of videos) v.currentTime = frame / hz;
}
function tick(token) {
  if (token !== generation || !playing) return;
  const [a,b] = videos;
  const next = Math.floor((a.currentTime + 0.0001) * hz);
  if (next !== frame) drawTime(next);
  if (a.ended || frame === 200) { seek(200); return; }
  if (!b.seeking && Math.abs(a.currentTime-b.currentTime) > 0.05) b.currentTime = a.currentTime;
  requestAnimationFrame(() => tick(token));
}
async function play() {
  if (input || fallback) return;
  if (!loaded) loadPair();
  if (frame === 200) seek(0);
  const token = ++generation;
  playing = true;
  labelPlay();
  try {
    await Promise.all(videos.map(v => {
      v.playbackRate = Number($("speed").value);
      v.muted = true;
      return v.play();
    }));
    if (token === generation) tick(token);
  } catch (err) {
    if (token === generation) {
      pause();
      if (err.name === "NotSupportedError") showStill();
      else $("note").textContent = tr("Press Play to start both recordings.", "点击播放可开始同步回放。");
    }
  }
}
function showStill() {
  if (fallback) return;
  fallback = true;
  pause();
  setView();
}
function setView() {
  $("stage").classList.toggle("input", input);
  $("input").textContent = input ? tr("Back to replay", "返回回放") : tr("Policy input", "查看策略首帧");
  $("input").setAttribute("aria-pressed", input);
  $("transport").hidden = fallback || input;
  panels.forEach((p, i) => {
    const still = p.querySelector(".still");
    const r = pair[i];
    videos[i].hidden = input || fallback;
    still.hidden = !videos[i].hidden;
    const src = mediaBase + r.id + (input ? "/input.png" : "/hold.jpg");
    if (!still.hidden && still.getAttribute("src") !== src) still.src = src;
    still.alt = input ? tr("Initial policy view. " + r.lang, "策略输入，" + r.zh)
      : tr("Hold frame. " + r.lang, "保持关键帧，" + r.zh);
    p.querySelector(".events").hidden = input || fallback;
  });
  if (inHome) {
    $("comparison-title").textContent = swap
      ? tr("One instruction, two layouts.", "同一指令，两种布局。")
      : tr("One scene, two instructions.", "同一场景，两条指令。");
  }
  const why = swap
    ? tr("The cubes stay in place. Swap two colors and see which cube the robot picks up.",
      "坐标不变，交换两个方块的颜色。观察机械臂是否会跟着目标颜色移动。")
    : tr("Choose a target on each side. Both replays start from the same scene.",
      "为 A 和 B 分别选一个目标颜色，比较从同一初态出发的两次抓取。");
  const what = input ? tr("These are the original 224 × 224 RGB inputs.", "这里是策略收到的 224 × 224 RGB 首帧。")
    : fallback ? tr("Video unavailable. Showing frame 110.", "当前浏览器无法解码视频，已显示第 110 帧。") : "";
  $("note").textContent = [why, what].filter(Boolean).join(tr(" ", ""));
}
function selectColor(side, j) {
  if (targets[side] === j) return;
  const old = targets[side];
  if (targets[1-side] === j) targets[1-side] = old;
  targets[side] = j;
  const resume = playing;
  render();
  if (resume) play();
}
function refreshViewerText() {
  const scene = scenes[index];
  scenes.forEach((s, i) => {
    const colors = s.main.map(r => tr(colorName(r.color), hues[r.color]));
    $("scene").options[i].text = String(s.id).padStart(2, "0") + "　" + colors.join(" ");
  });
  labelPlay();
  $("scene").value = index;
  $("prompt").setAttribute("aria-pressed", !swap);
  $("swap").setAttribute("aria-pressed", swap);
  pair.forEach((r, i) => {
    const p = panels[i], v = videos[i];
    p.querySelector(".title").textContent = swap
      ? [tr("Original", "原始顺序"), tr("Swapped", "交换颜色")][i] : tr("Instruction", "指令") + " " + (i + 1);
    const group = p.querySelector(".targets");
    group.replaceChildren();
    if (swap) {
      group.textContent = r.slots.map(c => tr(colorName(c), hues[c])).join(" · ");
      group.setAttribute("aria-label", tr("Colors from left to right", "从左到右的颜色"));
    } else {
      group.setAttribute("aria-label", (i ? "B" : "A") + tr(" target color", " 的目标颜色"));
      scene.main.forEach((entry, j) => {
        const c = entry.color;
        const b = button(colorName(c), () => {
          selectColor(i, j);
          group.children[j].focus({preventScroll:true});
        });
        b.title = colorName(c);
        b.setAttribute("aria-pressed", c === r.color);
        b.style.setProperty("--accent","var(--" + palette[c] + ")");
        const dot = document.createElement("i");
        dot.className = "dot";
        b.prepend(dot);
        group.append(b);
      });
    }
    const sentence = p.querySelector(".sentence");
    const marked = document.createElement("b");
    marked.textContent = r.color;
    marked.style.setProperty("--accent","var(--" + palette[r.color] + ")");
    const parts = r.lang.split(r.color);
    sentence.replaceChildren(parts[0], marked, parts[1]);
    sentence.title = tr(r.lang, r.zh);
    const events = p.querySelector(".events");
    events.replaceChildren();
    const landmarks = r.events.filter(e => e.name === "contact" || e.name === "lift");
    for (const e of [...landmarks,{name:"end",frame:200}]) {
      const label = {contact:tr("Contact", "接触"), lift:tr("Lift", "抬起"), end:tr("End", "终态")}[e.name];
      const b = button(label + " " + formatTime(e.frame) + " s", () => seek(e.frame));
      b.dataset.frame = e.frame;
      events.append(b);
    }
    v.setAttribute("aria-label", tr("Scripted expert replay. " + r.lang, r.zh + "脚本专家仿真回放"));
  });
  drawTime(frame);
  setView();
}
function loadPair() {
  loaded = true;
  pair.forEach((r, i) => {
    const v = videos[i];
    const src = mediaBase + r.id + "/clip.mp4";
    v.onerror = showStill;
    if (v.getAttribute("src") !== src || v.error) {
      v.poster = mediaBase + r.id + "/start.jpg";
      v.src = src;
    }
    v.currentTime = frame / hz;
  });
}
function render() {
  pause();
  const scene = scenes[index];
  pair = swap ? [scene.main.find(r => r.color === scene.swap.color), scene.swap]
    : targets.map(j => scene.main[j]);
  fallback = false;
  if (loaded) loadPair();
  const variant = swap ? "swap" : pair[0].color;
  $("command").textContent = "colors-bench demo --suite CUBES-COLORS --task-id " + scene.id +
    " --seed " + CUBES.seed + " --variant " + variant;
  refreshViewerText();
}
function changeScene(k) {
  index = (k + scenes.length) % scenes.length;
  chooseDefault();
  frame = 0;
  render();
}
scenes.forEach((_, i) => $("scene").add(new Option("", i)));
$("catalog").hidden = scenes.length === 1;
$("scene").onchange = e => changeScene(Number(e.target.value));
$("prev").onclick = () => changeScene(index - 1);
$("next").onclick = () => changeScene(index + 1);
function comparison(next) {
  if (swap === next) return;
  const resume = playing;
  swap = next;
  render();
  if (resume) play();
}
$("prompt").onclick = () => comparison(false);
$("swap").onclick = () => comparison(true);
$("input").onclick = () => { pause(); input = !input; setView(); };
$("play").onclick = () => playing ? pause() : play();
$("seek").oninput = e => seek(Number(e.target.value));
$("back").onclick = () => { seek(0); play(); };
$("speed").onchange = e => videos.forEach(v => { v.playbackRate = Number(e.target.value); });
function bindCopy(id, source, label, english = "Copy") {
  const control = $(id);
  let timer, attempt = 0;
  function reset() {
    attempt++;
    clearTimeout(timer);
    delete control.dataset.pass;
    control.textContent = tr(english, label);
  }
  control.onclick = async () => {
    const node = $(source);
    reset();
    const request = attempt, value = node.textContent;
    try {
      await navigator.clipboard.writeText(value);
      if (request !== attempt || value !== node.textContent) return;
      control.dataset.pass = "";
      control.textContent = tr("Copied", "已复制");
    } catch {
      if (request !== attempt || value !== node.textContent) return;
      node.hidden = false;
      const range = document.createRange();
      range.selectNodeContents(node);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      control.textContent = tr("Copy manually", "请手动复制");
    }
    timer = setTimeout(reset, 1800);
  };
  return reset;
}
bindCopy("copy", "command", inHome ? "复制" : "复制命令");
document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
if ($("version")) $("version").textContent = CUBES.revision + "　/　seed " + CUBES.seed;
changeScene(0);
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
if (observeReplay) {
  // Start once when both clips are in view. Never restart a manually paused replay.
  let introduced = false;
  const observer = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting && !loaded) loadPair();
    if (!entry.isIntersecting && playing) pause();
    if (entry.intersectionRatio < 0.35 || introduced) return;
    introduced = true;
    if (!playing && !frame && !reduceMotion.matches && !document.hidden) play();
  }, {threshold:[0, 0.35]});
  observer.observe($("stage"));
} else if (!inHome && !reduceMotion.matches) play();
