"use strict";
// Both scenes use the same simulation clock. Switching prompts keeps the frame.
const $ = id => document.getElementById(id);
const mediaBase = document.currentScript.dataset.media || "";
const { scenes, hues, hz } = CUBES;
const panels = ["A", "B"].map(letter => {
  const el = $("panel").content.firstElementChild.cloneNode(true);
  el.querySelector(".letter").textContent = letter;
  el.querySelector(".targets").setAttribute("aria-label", letter + " 的目标颜色");
  $("stage").append(el);
  return el;
});
const videos = panels.map(p => p.querySelector("video"));
const palette = {red:"red", green:"green", blue:"sky", orange:"orange", yellow:"yellow", purple:"purple"};
const title = c => hues[c] + "色";
let index = 0, swap = false, input = false, targets, pair;
let playing = false, frame = 0, generation = 0, fallback = false;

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
  $("time").textContent = formatTime(frame) + " / 10.00 s";
  for (const p of panels) {
    const entries = Array.from(p.querySelectorAll(".events button"));
    const last = entries.filter(b => Number(b.dataset.frame) <= frame).pop();
    entries.forEach(b => b.classList.toggle("active", last === b));
  }
}
function pause() {
  generation++;
  playing = false;
  for (const v of videos) v.pause();
  $("play").textContent = frame === 200 ? "再看" : "播放";
}
function seek(k) {
  pause();
  drawTime(k);
  for (const v of videos) v.currentTime = frame / hz;
}
function tick(token) {
  if (token !== generation || !playing) return;
  const [a,b] = videos;
  drawTime(Math.floor((a.currentTime + 0.0001) * hz));
  if (a.ended || frame === 200) { seek(200); return; }
  if (!b.seeking && Math.abs(a.currentTime-b.currentTime) > 0.05) b.currentTime = a.currentTime;
  requestAnimationFrame(() => tick(token));
}
async function play() {
  if (input || fallback) return;
  if (frame === 200) seek(0);
  const token = ++generation;
  playing = true;
  $("play").textContent = "暂停";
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
      else $("note").textContent = "浏览器暂停了自动播放。点击播放可继续。";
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
  pause();
  $("stage").classList.toggle("input", input);
  $("input").textContent = input ? "返回回放" : "查看策略首帧";
  $("input").setAttribute("aria-pressed", input);
  $("transport").hidden = fallback || input;
  panels.forEach((p, i) => {
    const still = p.querySelector(".still");
    const r = pair[i];
    videos[i].hidden = input || fallback;
    still.hidden = !videos[i].hidden;
    still.src = mediaBase + r.id + (input ? "/input.png" : "/hold.jpg");
    still.alt = (input ? "策略输入，" : "保持关键帧，") + r.zh;
    p.querySelector(".events").hidden = input || fallback;
  });
  const why = swap
    ? "同一句指令，方块的三处坐标不变。交换目标与干扰块的颜色，检查抓取是否跟着颜色走。"
    : "两条轨迹从同一张桌面画面开始。切换目标颜色，比较机械臂第一次抓起的方块。";
  const what = input ? "策略首帧为原始 224 × 224 RGB。" :
    fallback ? "当前浏览器无法解码视频，已显示第 110 帧。" : "当前为斜视回放，可切换到策略首帧。";
  $("note").textContent = why + " " + what;
}
function selectColor(side, j) {
  const old = targets[side];
  if (targets[1-side] === j) targets[1-side] = old;
  targets[side] = j;
  render();
}
function render() {
  pause();
  fallback = false;
  const scene = scenes[index];
  pair = swap ? [scene.main.find(r => r.color === scene.swap.color), scene.swap]
    : targets.map(j => scene.main[j]);
  $("scene").value = index;
  $("prompt").setAttribute("aria-pressed", !swap);
  $("swap").setAttribute("aria-pressed", swap);
  pair.forEach((r, i) => {
    const p = panels[i], v = videos[i];
    p.querySelector(".title").textContent = swap ? ["原始顺序", "交换颜色"][i] : ["指令一", "指令二"][i];
    const group = p.querySelector(".targets");
    group.replaceChildren();
    if (swap) {
      group.textContent = r.slots.map(c => hues[c]).join("　·　");
      group.setAttribute("aria-label","从左到右的颜色");
    } else {
      group.setAttribute("aria-label", (i ? "B" : "A") + " 的目标颜色");
      scene.main.forEach((entry, j) => {
        const c = entry.color;
        const b = button(title(c), () => {
          selectColor(i, j);
          group.children[j].focus({preventScroll:true});
        });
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
    sentence.title = r.zh;
    const events = p.querySelector(".events");
    events.replaceChildren();
    const landmarks = r.events.filter(e => e.name === "contact" || e.name === "lift");
    for (const e of [...landmarks,{name:"end",frame:200}]) {
      const label = {contact:"接触",lift:"抬起",end:"终态"}[e.name];
      const b = button(label + " " + formatTime(e.frame) + " s", () => seek(e.frame));
      b.dataset.frame = e.frame;
      events.append(b);
    }
    v.onerror = showStill;
    v.setAttribute("aria-label", r.zh + "脚本专家仿真回放");
    v.poster = mediaBase + r.id + "/start.jpg";
    v.src = mediaBase + r.id + "/clip.mp4";
    v.currentTime = frame / hz;
  });
  const variant = swap ? "swap" : pair[0].color;
  $("command").textContent = "colors-bench demo --suite CUBES-COLORS --task-id " + scene.id +
    " --seed " + CUBES.seed + " --variant " + variant;
  drawTime(frame);
  setView();
}
function changeScene(k) {
  index = (k + scenes.length) % scenes.length;
  chooseDefault();
  frame = 0;
  render();
}
scenes.forEach((s,i) => {
  const label = String(s.id).padStart(2,"0") + "　" + s.main.map(r => hues[r.color]).join(" ");
  $("scene").add(new Option(label, i));
});
$("catalog").hidden = scenes.length === 1;
$("scene").onchange = e => changeScene(Number(e.target.value));
$("prev").onclick = () => changeScene(index - 1);
$("next").onclick = () => changeScene(index + 1);
$("prompt").onclick = () => { swap = false; render(); };
$("swap").onclick = () => { swap = true; render(); };
$("input").onclick = () => { input = !input; setView(); };
$("play").onclick = () => playing ? pause() : play();
$("seek").oninput = e => seek(Number(e.target.value));
$("back").onclick = () => { seek(0); play(); };
$("speed").onchange = e => videos.forEach(v => { v.playbackRate = Number(e.target.value); });
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("command").textContent);
    $("copy").textContent = "已复制";
  } catch {
    const range = document.createRange();
    range.selectNodeContents($("command"));
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    $("copy").textContent = "请手动复制";
  }
  setTimeout(() => { $("copy").textContent = "复制命令"; }, 1800);
};
document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
$("version").textContent = CUBES.revision + "　/　seed " + CUBES.seed;
changeScene(0);
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play();
