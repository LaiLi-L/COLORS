"use strict";
// The shared replay controller in cubes/viewer.js also powers the standalone gallery.
(() => {
  const {suites: original, rows, studio, release, tag} = PORTAL;
  const suites = original.map(s => TRAINING[s.id] ? {...s, ...TRAINING[s.id]} : s);
  const all = selector => [...document.querySelectorAll(selector)];
  const text = (id, value) => { $(id).textContent = value; };
  const pad = n => String(n).padStart(2, "0");
  const version = "1.2.0";
  const assets = release + "/releases/download/v" + version + "/";
  const assetUrl = file => release + "/releases/download/" + file.tag + "/" + file.file;
  const datasets = suites.filter(s => s.files.length);
  const archives = original.filter(s => s.files.length);
  const bytes = files => files.reduce((total, f) => total + f.bytes, 0);
  const size = n => n >= 1e9 ? (n / 1e9).toFixed(2) + " GB" : (n / 1e6).toFixed(1) + " MB";
  const labels = all("[data-zh]").map(el => [el, el.textContent, el.dataset.zh]);
  const accessible = all("[data-label-zh]").map(el => [el, el.getAttribute("aria-label"), el.dataset.labelZh]);
  const preview = document.querySelector(".studio-preview");
  const previewAlt = preview.alt;
  const nav = all("#main-nav a");
  const query = new URLSearchParams(location.search);
  let active = Math.max(0, suites.findIndex(s => s.id === query.get("suite")));
  let tab = "shell", task = 0, install = "base";

  function menu(open) {
    $("main-nav").classList.toggle("open", open);
    $("menu").setAttribute("aria-expanded", open);
  }
  $("menu").onclick = e => {
    const open = $("menu").getAttribute("aria-expanded") !== "true";
    menu(open);
    if (open && !e.detail) nav[0].focus();
  };
  document.addEventListener("click", e => {
    if (!e.target.closest("#menu")) menu(false);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && $("main-nav").classList.contains("open")) {
      menu(false);
      $("menu").focus();
    }
  });
  $("top").addEventListener("focusout", e => {
    if (e.relatedTarget && !$("top").contains(e.relatedTarget)) menu(false);
  });
  function markSection() {
    const edge = $("top").offsetHeight + Math.min(120, innerHeight / 5);
    const bottom = scrollY + innerHeight >= document.documentElement.scrollHeight - 1;
    const current = bottom ? nav[nav.length - 1]
      : nav.filter(a => $(a.hash.slice(1)).getBoundingClientRect().top <= edge).pop() || nav[0];
    for (const a of nav) {
      if (a === current) a.setAttribute("aria-current", "location");
      else a.removeAttribute("aria-current");
    }
  }
  let frameRequest;
  function markSoon() {
    if (!frameRequest) frameRequest = requestAnimationFrame(() => {
      markSection();
      frameRequest = null;
    });
  }
  window.addEventListener("scroll", markSoon, {passive:true});
  window.addEventListener("resize", markSoon);

  // Each clip starts and ends on a rendered pose. Keep just the newest request
  // while a clip plays, then continue from the cube the gripper actually holds.
  const product = document.querySelector(".product");
  const swatches = all(".picker button");
  const motion = $("motion"), pose = $("pose");
  let target = product.dataset.target, held = target, moving = null;
  function reveal(element, offset = 6) {
    if (reduceMotion.matches || !element.animate) return;
    element.getAnimations().filter(a => a.id === "reveal").forEach(a => a.cancel());
    element.animate([{opacity:0.35, transform:"translateY(" + offset + "px)"}, {opacity:1, transform:"none"}],
      {id:"reveal", duration:230, easing:"cubic-bezier(.2,.7,.2,1)"});
  }
  function describeTarget() {
    text("target-word", tr(target, colorName(target)));
    $("target-word").style.setProperty("--tone", "var(--" + palette[target] + ")");
    pose.alt = tr("A Panda gripper holding the " + target + " cube above the other two cubes",
      "Panda 夹爪在另外两个方块上方握住" + colorName(target) + "方块");
    product.style.setProperty("--choice", swatches.findIndex(b => b.dataset.color === target));
    for (const b of swatches) {
      b.setAttribute("aria-label", colorName(b.dataset.color));
      b.setAttribute("aria-pressed", b.dataset.color === target);
      b.title = colorName(b.dataset.color);
    }
  }
  function finishMotion() {
    clearTimeout(moving?.timer);
    moving = null;
    held = target;
    motion.pause();
    motion.classList.remove("running");
    const image = "hero/" + target + ".jpg";
    if (pose.getAttribute("src") !== image) pose.src = image;
    if (motion.hasAttribute("src")) {
      motion.removeAttribute("src");
      motion.load();
    }
  }
  function advance() {
    if (reduceMotion.matches || document.hidden || navigator.connection?.saveData ||
        !motion.canPlayType("video/mp4")) {
      finishMotion();
      return;
    }
    if (moving) {
      motion.playbackRate = moving.to === target ? 1.2 : 1.8;
      return;
    }
    const step = {to:target, timer:setTimeout(finishMotion, 6000)};
    moving = step;
    motion.src = "hero/" + held + "-" + step.to + ".mp4";
    motion.muted = true;
    motion.play().catch(() => { if (moving === step) finishMotion(); });
  }
  function pick(color) {
    if (color === target) return;
    const word = $("target-word"), noun = word.nextElementSibling;
    const left = noun.getBoundingClientRect().left;
    target = product.dataset.target = color;
    describeTarget();
    reveal(word, 5);
    if (!reduceMotion.matches && noun.animate) {
      noun.getAnimations().forEach(a => a.cancel());
      const shift = left - noun.getBoundingClientRect().left;
      const timing = {duration:230, easing:"cubic-bezier(.2,.7,.2,1)"};
      if (shift) noun.animate([{transform:"translateX(" + shift + "px)"}, {transform:"none"}], timing);
      if (shift < 0) word.animate([{clipPath:"inset(-30% " + (-shift) + "px -30% -10%)"},
        {clipPath:"inset(-30% -1px -30% -10%)"}], timing);
    }
    advance();
  }
  motion.onplaying = () => {
    if (!moving) return;
    motion.playbackRate = moving.to === target ? 1.2 : 1.8;
    motion.classList.add("running");
    pose.src = "hero/" + moving.to + ".jpg";
  };
  motion.onended = async () => {
    const step = moving;
    if (!step) return;
    // Hold the final frame while the full resolution still is decoded.
    try { await pose.decode(); } catch { /* The still can also load normally. */ }
    if (step !== moving) return;
    if (step.to === target) return finishMotion();
    clearTimeout(step.timer);
    motion.classList.remove("running");
    held = step.to;
    moving = null;
    advance();
  };
  motion.onerror = () => { if (moving && motion.error) finishMotion(); };
  swatches.forEach((b, i) => {
    b.onclick = () => pick(b.dataset.color);
    b.onkeydown = e => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      e.preventDefault();
      const next = swatches[(i + (e.key === "ArrowRight" ? 1 : -1) + swatches.length) % swatches.length];
      next.focus({preventScroll:true});
      next.click();
    };
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && motion.hasAttribute("src")) finishMotion();
  });
  reduceMotion.addEventListener("change", e => {
    if (e.matches) { finishMotion(); pause(); }
  });

  function watch(scene, color) {
    input = swap = false;
    index = scene;
    chooseDefault();
    const requested = scenes[index].main.findIndex(r => r.color === color);
    if (requested >= 0) targets = [requested, (requested + 1) % 3];
    frame = 0;
    render();
    // Land on a complete heading, toolbar or camera pair. Keep the timeline in view.
    const demo = $("demo");
    const top = demo.getBoundingClientRect().top;
    const end = $("transport").getBoundingClientRect().bottom;
    const space = innerHeight - $("top").offsetHeight;
    let start = top;
    for (const block of demo.querySelectorAll(".section-heading, #comparison-title, #note, .toolbar, #stage")) {
      if (end - start <= space - 12) break;
      start = block.getBoundingClientRect().top - 12;
    }
    demo.style.scrollMarginTop = Math.round(top - start) + "px";
    play();
  }
  $("watch").onclick = () => watch(0, target);

  // Use the same reference for the instruction, image, code and Studio link.
  const tabs = ["shell", "python", "train"];
  function studioLink(action, ref) {
    return $("studio-open").getAttribute("href") + "#" + action + "=" + encodeURIComponent(JSON.stringify(ref));
  }
  function featuredReference(suite) {
    if (suite.id !== suites[active].id) return suite.reference;
    const entry = active ? suite : rows[task];
    return tab === "train" && suite.demonstrations ? entry.demonstration : entry.reference;
  }
  function snippet() {
    const suite = suites[active];
    const id = active ? 0 : task;
    const entry = active ? suite : rows[id];
    $("train-tab").hidden = !suite.demonstrations;
    if (!suite.demonstrations && tab === "train") tab = "shell";
    const training = tab === "train";
    const ref = featuredReference(suite);
    const lang = training ? entry.demo_language : entry.language;
    const open = $("studio-task");
    $("recording-link").hidden = !suite.demonstrations;
    $("recording-link").href = "recordings.html#suite=" + suite.id + "&task=" + id;
    open.href = studioLink("task", ref);
    open.textContent = training ? tr("Open demo 0 in Studio Web ↗", "在 Studio Web 中查看示教 0 ↗")
      : tr("Open task in Studio Web ↗", "在 Studio Web 中打开任务 ↗");
    const demo = " --suite " + suite.id + " --task-id " + id;
    const commands = {
      shell: "colors-bench demo" + demo + " --split " + suite.split,
      python: ["import colors", "", 'suite = colors.load("' + suite.id + '", split="' + suite.split + '")',
        "task = suite.get_task(" + id + ")", "print(task.language)"].join("\n"),
      train: ["colors-bench fetch" + demo, "colors-bench demos" + demo + " --verify",
        "colors-bench replay-demo" + demo + " --demo-id 0"].join("\n")
    };
    text("snippet", commands[tab]);
    for (const key of tabs) $(key + "-tab").setAttribute("aria-pressed", key === tab);
    text("example", lang);
    const image = $("suite-img");
    const wide = !training && !active && !task;
    image.parentElement.classList.toggle("wide", wide);
    const src = training ? "demos/inputs/" + ref.episode_id + ".png"
      : !active && task ? "cubes/inputs/" + pad(task) + ".png" : suite.image;
    if (image.getAttribute("src") !== src) image.src = src;
    const split = training ? tr("Train", "训练") : suite.demonstrations ? tr("Test", "测试") : tr("Diagnostic", "诊断");
    const view = wide ? tr("Hold", "保持阶段") : tr("First frame", "首帧");
    const caption = [split + " " + pad(id), ...(training ? [tr("Demo 0 · v1.0", "示教 0 · v1.0")] : []), view].join(" · ");
    text("scene-caption", caption);
    image.alt = suite.name + " · " + caption + ". " + lang;
    const hint = {
      shell: tr("Run the scripted expert with the simulation package.", "安装仿真依赖后运行脚本专家。"),
      python: tr("Read the registered instruction with the base package.", "安装基础包即可读取任务指令。"),
      train: tr("Download and verify this training shard, then replay its first demonstration in the simulator.",
        "下载并校验本任务的训练数据分片，再用仿真环境重放第一条示教。")
    };
    text("availability", hint[tab]);
  }
  for (const key of tabs) $(key + "-tab").onclick = () => {
    if (key === tab) return;
    tab = key;
    snippet();
    reveal($("snippet").parentElement, 3);
  };

  function suiteIndex() {
    const benchmarks = datasets.length;
    const diagnostics = suites.length - benchmarks;
    const total = suites.reduce((sum, s) => sum + s.demonstrations, 0).toLocaleString("en-US");
    const volume = size(bytes(datasets.flatMap(s => s.files)));
    text("overview", "v1.2 · " + tr(benchmarks + " benchmark suites, " + diagnostics + " diagnostic sets and " + total +
      " dual-camera demonstrations (" + volume + ").", benchmarks + " 套基准、" + diagnostics +
      " 套诊断，共 " + total + " 条双相机示教（" + volume + "）。"));
    $("suites").replaceChildren();
    $("choose-suite").replaceChildren();
    $("props-suite").replaceChildren();
    let group, propGroup;
    for (const [i, s] of suites.entries()) {
      if (s.category !== suites[i - 1]?.category) {
        const heading = document.createElement("div");
        heading.className = "group-heading";
        heading.textContent = s.demonstrations ? tr("Benchmark suites", "基准套件") : tr("Diagnostics", "诊断套件");
        $("suites").append(heading);
        group = document.createElement("optgroup");
        group.label = heading.textContent;
        $("choose-suite").append(group);
        propGroup = group.cloneNode(false);
        $("props-suite").append(propGroup);
      }
      $("suites").append(button(s.name, () => selectSuite(i)));
      group.append(new Option(s.name, i));
      if (s.props) propGroup.append(new Option(s.name, s.id));
    }
  }
  $("choose-suite").onchange = e => selectSuite(Number(e.target.value));
  function selectSuite(k) {
    const changed = active !== k;
    active = k;
    const suite = suites[k];
    all("#suites button").forEach((b, i) => b.setAttribute("aria-pressed", i === k));
    $("choose-suite").value = k;
    text("suite-title", suite.name);
    text("aim", tr(suite.question, suite.aim));
    const paired = suite.id === "colors_matched";
    $("contrast-study").hidden = !paired;
    if (suite.demonstrations) {
      const n = suite.splits.train;
      const unit = suite.id === "CUBES-COLORS" ? tr("color sets", "组三色")
        : paired ? tr("instructions", "条指令") : tr("tasks", "个任务");
      const coverage = n + " " + unit + " × " + suite.demonstrations / n;
      text("count", suite.demonstrations.toLocaleString("en-US") + tr(" demos", " 条示教") + " · " + coverage);
    } else {
      text("count", tr("Diagnostic set", "独立诊断"));
    }
    const {preview} = suite, tag = $("suite-tag"), axes = $("suite-axes"), video = $("suite-video");
    tag.hidden = $("suite-preview").hidden = $("suite-download").hidden = !preview;
    $("suite-props").hidden = !suite.props;
    if (preview) {
      $("suite-download").querySelector("span").textContent = "HDF5 · " + size(bytes(suite.files));
      const {value, label, count, axes:levels} = preview.difficulty;
      tag.src = preview.tag;
      tag.alt = value + " " + label;
      tag.title = tr("Based on " + count + " test episodes", "按 " + count + " 个测试回合汇总");
      axes.src = preview.axes;
      const names = tr(["Color", "Shape", "Space", "Operation", "Sequence", "Object count"],
        ["颜色", "形状", "方位", "操作", "序列", "操作物体数"]);
      axes.alt = names.map((name, i) => name + " " + levels[i]).join(tr(", ", "，"));
      $("difficulty-guide").title = tr("How difficulty is scored", "查看难度评分说明");
      video.href = preview.video || "#demo";
      video.textContent = paired ? tr("Compare red and blue ↗", "对照红色与蓝色 ↗")
        : preview.video ? tr("Watch dual-camera demo ↗", "观看双相机示教 ↗")
        : tr("Compare grasps on task 00 ↑", "对照任务 00 的抓取回放 ↑");
      video.title = paired ? tr("Train · Tasks 04 and 44 · Demo 26", "训练分区 · 任务 04 和 44 · 示教 26")
        : preview.video ? tr("Train · Task 00 · Demo 0", "训练分区 · 任务 00 · 示教 0")
        : tr("Task 00 · Three target colors", "任务 00 · 三种目标颜色");
      if (preview.video) video.setAttribute("aria-haspopup", "dialog");
      else video.removeAttribute("aria-haspopup");
    } else {
      tag.removeAttribute("src");
      axes.removeAttribute("src");
      video.removeAttribute("href");
      video.removeAttribute("aria-haspopup");
    }
    const labels = {train:tr("Train", "训练"), val:tr("Validation", "验证"), id:tr("ID control", "分布内"),
      test:tr("Test", "测试"), diagnostic:tr("Diagnostic tasks", "诊断任务")};
    if (suite.id === "colors_length") {
      labels.id = tr("Short", "短序列");
      labels.test = tr("Long", "长序列");
    }
    const splits = Object.entries(labels).filter(([key]) => key in suite.splits)
      .map(([key, label]) => [label, suite.splits[key]]);
    if (!k) splits.push([tr("Main trials", "主测回合"), preview.difficulty.count], [tr("Swaps", "换色回合"), rows.length]);
    $("partitions").replaceChildren();
    for (const [label, value] of splits) {
      const group = document.createElement("div");
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = label;
      dd.textContent = value;
      group.append(dt, dd);
      $("partitions").append(group);
    }
    $("cube-details").hidden = k !== 0;
    snippet();
    if (changed) reveal(document.querySelector(".suite-body"));
  }

  function selectTask(row, nextTab) {
    task = row.id;
    tab = nextTab;
    snippet();
    if (tab === "shell") document.querySelector(".suite-body").scrollIntoView();
    else document.querySelector(".snippet").scrollIntoView({block:"center"});
    $(tab + "-tab").focus({preventScroll:true});
  }
  function table() {
    const body = $("table-body");
    const selected = $("hue").value;
    body.replaceChildren();
    for (const row of rows) {
      if (selected && !row.slots.includes(selected)) continue;
      const line = body.insertRow();
      line.insertCell().textContent = pad(row.id);
      for (const name of [...row.slots, row.target]) {
        const cell = line.insertCell();
        const chip = document.createElement("i");
        chip.className = "dot";
        chip.style.setProperty("--accent", "var(--" + palette[name] + ")");
        cell.append(chip, colorName(name));
      }
      const demos = button(tr("50 demos ↓", "50 条 ↓"), () => {
        task = row.id;
        tab = "train";
        snippet();
        openData("file", "1.0");
      });
      demos.setAttribute("aria-haspopup", "dialog");
      const prefix = tr("Task ", "任务 ") + pad(row.id) + " · ";
      demos.setAttribute("aria-label", prefix + tr("Download 50 demos", "下载 50 条示教"));
      line.insertCell().append(demos);
      const scene = scenes.findIndex(s => s.id === row.id);
      const view = button(scene >= 0 ? tr("Replay", "回放") : tr("First frame", "首帧"), () => {
        if (scene < 0) return selectTask(row, "shell");
        watch(scene, row.target);
        $("demo").scrollIntoView();
        $("play").focus({preventScroll:true});
      });
      const code = button(tr("Code", "代码"), () => selectTask(row, "python"));
      for (const control of [view, code]) control.setAttribute("aria-label", prefix + control.textContent);
      line.insertCell().append(view, code);
    }
    text("matches", body.rows.length + " / " + rows.length + tr(" tasks", " 个任务"));
  }
  $("hue").onchange = table;

  function installCommand(key) {
    const extras = key === "base" ? "" : "[" + key + "]";
    const wheel = assets + "colors_bench-" + version + "-py3-none-any.whl";
    return 'python -m pip install "colors-bench' + extras + " @ " + wheel + '"';
  }

  // Prop kits include diagnostics and use site-relative archives in both online and offline builds.
  const propSuite = $("props-suite"), formats = all("#props-format button");
  let propFormat = "stl";
  function propSelection() {
    return suites.find(s => s.id === propSuite.value);
  }
  function showPropFile(format) {
    propFormat = format;
    const suite = propSelection(), file = suite.props.files[format];
    for (const b of formats) b.setAttribute("aria-pressed", b.dataset.format === format);
    const type = format.toUpperCase(), link = $("props-link");
    const volume = file.bytes >= 1e6 ? size(file.bytes) : file.bytes >= 1000 ?
      (file.bytes / 1000).toFixed(1) + " kB" : file.bytes + " B";
    link.href = file.file;
    link.download = file.file.split("/").pop();
    link.querySelector("span").textContent = tr("Download ", "下载 ") + type;
    link.setAttribute("aria-label", [link.textContent, suite.name, "ZIP", volume].join(" · "));
    text("props-size", type + " · ZIP · " + volume);
    text("props-file", link.download);
    text("props-sha", file.sha256);
  }
  function showProps() {
    const selected = propSelection();
    const {parts} = selected.props;
    // Keep the exact task or demo visible on the benchmark page. Switching
    // suites inside this dialog uses the new suite's example start.
    $("props-sheet").href = studioLink("setup", featuredReference(selected));
    const count = parts.reduce((n, part) => n + part.qty, 0);
    text("props-total", count + tr(count === 1 ? " part" : " parts", " 件道具"));
    const body = $("props-parts");
    body.replaceChildren();
    for (const part of parts) {
      const row = body.insertRow();
      row.insertCell().textContent = tr(part.name, part.zh);
      row.insertCell().textContent = part.size_mm.join(" × ");
      row.insertCell().textContent = part.qty;
    }
    $("props-list").scrollTop = 0;
    showPropFile(propFormat);
    if ($("props-dialog").open) reveal(body, 3);
  }
  propSuite.onchange = showProps;
  for (const b of formats) b.onclick = () => showPropFile(b.dataset.format);
  $("suite-props").onclick = () => {
    pause();
    propSuite.value = suites[active].id;
    $("props-check").open = false;
    showProps();
    $("props-dialog").showModal();
    $("props-dialog").scrollTop = 0;
  };

  // GitHub serves individual HDF5 files. Batch downloads use the resumable CLI
  // or a URL list, so the browser never needs to buffer a dataset in memory.
  const scopes = all("[data-scope]");
  const dataSuite = $("data-suite"), dataFile = $("data-file");
  const resetDownload = bindCopy("copy-data", "data-command", "复制");
  const resetImport = bindCopy("copy-import", "import-command", "复制");
  const resetLink = bindCopy("copy-url", "file-url", "复制链接", "Copy link");
  for (const suite of datasets) dataSuite.add(new Option(suite.name, suite.id));
  const edition = $("data-edition");
  const currentData = () => edition.value === "1.2";
  const collections = () => currentData() ? datasets : archives;
  if (query.get("edition") === "1.0") edition.value = "1.0";
  bindCopy("copy-update", "update-command", "复制");
  let scope = "file", fetchCommands = [];

  const taskRange = f => f.first === f.last ? pad(f.first) : pad(f.first) + "–" + pad(f.last);
  function listFiles(id) {
    const suite = collections()[dataSuite.selectedIndex];
    dataFile.replaceChildren();
    for (const f of suite.files) {
      if (currentData()) {
        dataFile.add(new Option(String(f.shard).padStart(3, "0"), f.shard, false,
          f.shard === (suite.firstShard[id] ?? 0)));
      } else {
        dataFile.add(new Option(taskRange(f), f.first, false, id >= f.first && id <= f.last));
      }
    }
  }
  function browseFiles(chosen) {
    const list = $("data-files");
    list.replaceChildren();
    for (const suite of chosen) {
      if (chosen.length > 1) {
        const title = document.createElement("strong");
        title.textContent = suite.name + " · " + size(bytes(suite.files));
        list.append(title);
      }
      for (const file of suite.files) {
        const link = document.createElement("a"), volume = document.createElement("span");
        link.href = assetUrl(file);
        link.title = link.download = file.file;
        link.textContent = currentData()
          ? tr("Shard ", "分片 ") + String(file.shard).padStart(3, "0") + " · " + file.episodes + tr(" demos", " 条示教")
          : tr(file.first === file.last ? "Task " : "Tasks ", "任务 ") + taskRange(file);
        volume.textContent = size(file.bytes) + " ↓";
        link.setAttribute("aria-label", [suite.name, link.textContent, file.file, volume.textContent].join(" · "));
        link.append(volume);
        list.append(link);
      }
    }
    list.scrollTop = 0;
  }
  function saveTextLink(id, name, lines) {
    const link = $(id);
    link.download = name;
    link.href = "data:text/plain;charset=utf-8," + encodeURIComponent(lines.join("\n") + "\n");
  }
  function renderCommand() {
    resetDownload();
    const setup = $("with-install").checked ? [installCommand("data")] : [];
    text("data-command", [...setup, ...fetchCommands].join("\n"));
  }
  function showSelection(next) {
    const dialog = $("data-dialog");
    const resize = dialog.open && !reduceMotion.matches && dialog.animate && next !== scope;
    const previousHeight = resize ? dialog.offsetHeight : 0;
    if (resize) dialog.getAnimations().filter(a => a.id === "resize").forEach(a => a.cancel());
    resetImport();
    resetLink();
    const single = next === "file", full = next === "all";
    const suite = collections()[dataSuite.selectedIndex];
    const chosen = full ? collections() : [suite];
    const files = single ? [suite.files[dataFile.selectedIndex]] : chosen.flatMap(s => s.files);
    const episodes = files.reduce((sum, f) => sum + f.episodes, 0).toLocaleString("en-US");
    scope = next;
    scopes.forEach(b => b.setAttribute("aria-pressed", b.dataset.scope === scope));
    $("data-scopes").style.setProperty("--position", scopes.findIndex(b => b.dataset.scope === scope));
    $("data-fields").hidden = full;
    $("split-advice").hidden = !full;
    $("file-field").hidden = !single;
    const matched = chosen.some(s => s.id === "colors_matched");
    const latest = currentData();
    text("file-label", latest ? tr("Shard", "分片编号") : tr("Training task IDs", "训练任务编号"));
    const guide = latest ? tr("classic-training.md", "classic-training.zh-CN.md") : "dataset.md";
    $("edition-guide").href = location.protocol === "file:" ? guide : release + "/blob/v" + version + "/docs/" + guide;
    $("tray-upgrade").hidden = !latest || !matched || single;
    text("import-info", latest ? tr(
      "Run this in your download folder. The CLI verifies and copies the selected files into suite folders under DATA.",
      "在下载目录中执行命令，校验文件并将其复制到 DATA 下对应的套件文件夹。")
      : tr("Run this in the download folder to verify the files and install the index in place.",
        "在下载目录中执行命令，原地核验文件并安装索引。"));
    const rates = tr(
      "Controls run at 20 Hz. Each instruction has a full-rate example. Other camera streams run at 4 Hz in the five classic suites and 1 Hz in Contrasts.",
      "控制频率 20 Hz。每条指令有全帧示教。其余示教的双相机在五套经典数据中为 4 Hz，在 Contrasts 中为 1 Hz。");
    text("camera-rate", latest && (full || !matched) ? rates : matched ? tr(
      "Primitives-Contrasts stores both cameras at 20 Hz for demo 0 of every task and at 1 Hz for demos 1–49. Replay the saved states for full-rate RGB.",
      "Primitives-Contrasts 每题的第 0 条示教保留 20 Hz 双相机图像，第 1–49 条保存 1 Hz 图像。可从仿真状态重建 20 Hz 图像。")
      : tr("Both cameras record at 20 Hz, before each action.", "双相机以 20 Hz 记录每个动作前的画面。"));
    const sample = SAMPLES[suite.id];
    $("sample-row").hidden = full || !sample;
    if (sample) {
      const base = document.querySelector('meta[name="samples-base"]')?.content || "https://laili-l.github.io/COLORS/";
      $("sample-link").href = base + "downloads/samples/" + sample.file;
      text("sample-link", tr("v1.0 example · 1 demo + reader · ", "v1.0 示例 · 1 条示教和读取示例 · ") + size(sample.bytes) + " ↓");
      $("sample-preview").href = "recordings.html#suite=" + suite.id;
    }
    $("direct-download").hidden = !single;
    $("data-browser").hidden = $("url-list").hidden = single;
    $("file-url").hidden = true;
    const volume = bytes(files);
    const name = single ? files[0].file : full ? tr("All training data", "全部训练数据")
      : latest ? suite.name + " · v1.2" : tr("Training tasks ", "训练任务 ") + pad(files[0].first) + "–" + pad(files.at(-1).last);
    text("data-selection", name);
    text("data-size", [episodes + tr(" demos", " 条示教"), files.length +
      tr(single ? " file" : " files", " 个文件"), size(volume)].join(" · "));
    $("data-size").title = volume.toLocaleString("en-US") + tr(" bytes", " 字节");
    fetchCommands = chosen.map(s => "colors-bench fetch --suite " + (latest ? s.stem : s.id) +
      (latest ? " --edition 1.2" + (single ? " --shard " + files[0].shard : " --all") + " --root DATA"
        : (single ? " --task-id " + files[0].first : " --all")));
    if (single) {
      const link = $("file-link");
      link.href = assetUrl(files[0]);
      link.download = files[0].file;
      text("file-url", link.href);
    } else {
      $("file-link").removeAttribute("href");
      browseFiles(chosen);
    }
    text("import-command", fetchCommands.map(line => line + (latest ? " --source ." : " --source . --root .")).join("\n"));
    renderCommand();
    const prefix = (full ? "COLORS" : single ? files[0].file : latest ? suite.stem : suite.id) + "-v" + edition.value;
    saveTextLink("url-list", prefix + "-urls.txt", files.map(assetUrl));
    saveTextLink("checksum-list", prefix + ".sha256", files.map(f => f.sha256 + "  " + f.file));
    if (dialog.open) reveal($("data-totals"), 3);
    if (resize && previousHeight !== dialog.offsetHeight) {
      dialog.animate([{height:previousHeight + "px"}, {height:dialog.offsetHeight + "px"}],
        {id:"resize", duration:210, easing:"cubic-bezier(.2,.75,.2,1)"});
    }
  }
  function openData(mode, requested = null) {
    pause();
    if (requested) edition.value = requested;
    const suite = suites[active];
    dataSuite.value = suite.files.length ? suite.id : datasets[0].id;
    listFiles(active ? 0 : task);
    $("tray-upgrade").open = false;
    $("data-browser").open = $("data-import").open = false;
    showSelection(suite.files.length ? mode : "all");
    $("data-dialog").showModal();
    $("data-dialog").scrollTop = 0;
  }
  scopes.forEach(b => { b.onclick = () => {
    if (b.dataset.scope !== scope) showSelection(b.dataset.scope);
  }; });
  edition.onchange = () => {
    listFiles(dataSuite.value === "CUBES-COLORS" ? task : 0);
    $("tray-upgrade").open = false;
    showSelection(scope);
  };
  dataSuite.onchange = () => { listFiles(0); showSelection(scope); };
  dataFile.onchange = () => showSelection(scope);
  $("with-install").onchange = renderCommand;
  $("nav-data").onclick = () => {
    if ($("menu").getAttribute("aria-expanded") === "true") $("menu").focus();
    openData("file");
  };
  $("download-data").onclick = () => openData("file");
  $("suite-download").onclick = () => openData("suite");

  const packages = all("[data-package]");
  function installation(key) {
    install = key;
    packages.forEach(b => b.setAttribute("aria-pressed", b.dataset.package === key));
    const lines = [installCommand(key)];
    const windows = /^Win/.test(navigator.platform);
    if (key === "base") lines.push("colors-bench list");
    if (key === "data") lines.push("colors-bench fetch --suite Cubes-Colors --edition 1.2 --shard 0 --root DATA");
    if (key === "sim") {
      if (windows) lines.push("colors-bench doctor --prepare-windows");
      lines.push("colors-bench doctor --sim", "colors-bench demo --suite CUBES-COLORS --task-id 0");
    }
    const hints = {
      base: tr("List the suites and inspect tasks without starting a simulator.", "列出套件、查询任务，无需启动仿真。"),
      data: tr("Fetch 150 Cubes-Colors demonstrations from 50 shared scenes.",
        "下载 Cubes-Colors 的 50 个初态和 150 条示教。"),
      sim: tr("Includes the data tools. Check the simulator and run the first grasp on a desktop.",
        "包含数据工具。在桌面环境检查仿真并运行第一个抓取任务。")
    };
    text("install-code", lines.join("\n"));
    text("install-hint", hints[key]);
  }
  packages.forEach(b => { b.onclick = () => installation(b.dataset.package); });
  $("install").onclick = () => $("install-dialog").showModal();
  for (const dialog of all("dialog")) {
    dialog.querySelector("[data-dismiss]").onclick = () => dialog.close();
    dialog.onclick = e => {
      if (e.target !== dialog) return;
      const {top, left, right, bottom} = dialog.getBoundingClientRect();
      if (e.clientX < left || e.clientX > right || e.clientY < top || e.clientY > bottom) dialog.close();
    };
  }
  const media = $("media-dialog"), film = $("demo-film"), zoom = $("studio-zoom");
  $("suite-video").onclick = e => {
    const suite = suites[active];
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (!suite.preview.video) { watch(0, target); return; }
    e.preventDefault();
    pause();
    film.hidden = false;
    zoom.hidden = true;
    const paired = suite.id === "colors_matched";
    const reference = document.createElement("span");
    reference.className = "media-ref";
    reference.textContent = paired ? tr("Train 04 + 44 · Demo 26", "训练任务 04 和 44 · 示教 26")
      : tr("Train 00 · Demo 0", "训练任务 00 · 示教 0");
    $("media-title").replaceChildren(suite.name, reference);
    text("media-caption", paired ? tr(
      "Only the color changes. Place the red or blue cube on the raised platform.",
      "只换颜色词，把红色或蓝色方块放到台子上。") : suite.demo_language);
    film.setAttribute("aria-label", tr("Table and wrist cameras", "桌面与腕部相机"));
    film.poster = suite.preview.video.replace(".mp4", ".jpg");
    film.src = suite.preview.video;
    $("film-file").href = suite.preview.video;
    $("film-study").hidden = $("film-kit").hidden = !paired;
    $("film-file").hidden = false;
    media.showModal();
    film.play().catch(() => { /* Native play controls remain available. */ });
  };
  document.querySelector(".screenshot").onclick = () => {
    pause();
    film.hidden = true;
    $("film-study").hidden = $("film-kit").hidden = true;
    $("film-file").hidden = true;
    zoom.hidden = false;
    zoom.src = preview.src;
    zoom.alt = preview.alt;
    $("media-title").replaceChildren("COLORS Studio Web ", document.querySelector("#studio-title .studio-beta").cloneNode(true));
    text("media-caption", preview.alt);
    media.showModal();
  };
  media.onclose = () => {
    if (film.hasAttribute("src")) {
      film.pause();
      film.removeAttribute("src");
      film.load();
    }
  };
  bindCopy("copy-snippet", "snippet", "复制");
  bindCopy("copy-studio", "studio-command", "复制");
  bindCopy("copy-install", "install-code", "复制");
  text("studio-sha", "COLORS-Studio-Web.html · SHA-256  " + studio.sha256);
  if (location.protocol !== "file:") {
    const docs = release + "/blob/v" + version + "/";
    for (const a of all("[data-guide]")) a.href = docs + a.dataset.guide;
    $("difficulty-guide").href = docs + "protocols/generator-0.3.md#套件级评分";
  }

  function localize(locale) {
    const zh = locale === "zh-CN";
    document.documentElement.lang = zh ? "zh-CN" : "en";
    for (const link of all('[data-guide="docs/installation.md"]')) {
      const name = zh ? "getting-started.md" : "installation.md";
      link.href = location.protocol === "file:" ? name : release + "/blob/v" + version + "/docs/" + name;
    }
    for (const link of all("[data-board-doc]")) {
      const name = link.dataset.boardDoc + (zh ? ".zh-CN.md" : ".md");
      link.href = location.protocol === "file:" ? name : release + "/blob/v" + version + "/docs/" + name;
    }
    for (const [el, en, cn] of labels) el.textContent = tr(en, cn);
    for (const [el, en, cn] of accessible) el.setAttribute("aria-label", tr(en, cn));
    $("locale").setAttribute("aria-label", tr("切换到中文", "Switch to English"));
    const toggle = $("locale").querySelector("span");
    toggle.lang = tr("zh-CN", "en");
    toggle.textContent = tr("中文", "English");
    $("readme").href = release + tr("#readme", "/blob/main/README.zh-CN.md");
    const guides = location.protocol === "file:" ? "" : release + "/blob/main/docs/";
    $("reset-guide").href = guides + "replay-checks.md" + tr("", "#中文说明");
    $("studio-guide").href = guides + "studio.md" + tr("", "#中文说明");
    $("studio-install").href = guides + tr("installation.md#install-from-the-source-tree-with-uv",
      "getting-started.md#从源码安装");
    preview.alt = tr(previewAlt, preview.dataset.altZh);
    text("studio-meta", tr("Task registry ", "任务版本 ") + tag + " · " + (studio.bytes / 1048576).toFixed(1) +
      tr(" MiB · Works offline", " MiB · 支持离线使用"));
    const selected = $("hue").value;
    $("hue").replaceChildren(new Option(tr("All colors", "全部颜色"), ""));
    for (const c of ["red", "orange", "yellow", "green", "blue", "purple"]) {
      $("hue").add(new Option(colorName(c), c));
    }
    $("hue").value = selected;
    describeTarget();
    refreshViewerText();
    installation(install);
    suiteIndex();
    selectSuite(active);
    table();
    document.dispatchEvent(new Event("colors:locale"));
    markSoon();
  }
  const preference = "colors.home.locale";
  $("locale").onclick = () => {
    const lang = tr("zh-CN", "en");
    localize(lang);
    try { localStorage.setItem(preference, lang); } catch { /* Storage is optional on file URLs. */ }
  };
  let saved;
  try { saved = localStorage.getItem(preference); } catch { /* Use the default language. */ }
  localize(saved);
  if (query.get("download") === "1") openData("file");
})();
