"use strict";
(() => {
  const {suites, rows} = PORTAL;
  const info = id => document.getElementById(id);
  let active = 0, tab = "shell", task = 0;
  const pad = n => String(n).padStart(2, "0");
  const text = (id, value) => { info(id).textContent = value; };

  function copy(from, to) {
    const btn = info(to);
    btn.onclick = async () => {
      try {
        await navigator.clipboard.writeText(from.textContent);
        btn.textContent = "已复制";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(from);
        const selection = getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        btn.textContent = "请手动复制";
      }
      setTimeout(() => { btn.textContent = "复制"; }, 1800);
    };
  }

  function snippet() {
    const suite = suites[active];
    const id = active ? 0 : task;
    const lines = ["import colors", "", 'suite = colors.load("' + suite.id + '", split="' + suite.split + '")',
      "task = suite.get_task(" + id + ")", "print(task.language)"];
    const commands = {
      shell: "colors-bench demo --suite " + suite.id + " --task-id " + id + " --split " + suite.split,
      python: lines.join("\n"),
      train: [
        "colors-bench fetch --suite " + suite.id + " --task-id " + id,
        "colors-bench demos --suite " + suite.id + " --task-id " + id + " --verify",
        "colors-bench replay-demo --suite " + suite.id + " --task-id " + id
      ].join("\n")
    };
    info("train-tab").hidden = !suite.demonstrations;
    if (!suite.demonstrations && tab === "train") tab = "shell";
    const entry = active ? suite : rows[id];
    const ref = tab === "train" ? entry.demonstration : entry.reference;
    const open = info("studio-task");
    open.href = info("studio-open").getAttribute("href") + "#task=" + encodeURIComponent(JSON.stringify(ref));
    open.textContent = tab === "train" ? "在 Studio 中查看示教 0 ↗" : "在 Studio 中打开本题 ↗";
    text("snippet", commands[tab]);
    for (const key of Object.keys(commands)) info(key + "-tab").setAttribute("aria-pressed", key === tab);
  }

  function selectSuite(k) {
    active = k;
    const suite = suites[k];
    [...info("suites").children].forEach((b,i) => b.setAttribute("aria-pressed", i===k));
    text("suite-title", suite.name);
    const preview=suite.preview, tag=info("suite-tag"), axes=info("suite-axes"), video=info("suite-video");
    tag.hidden=info("suite-preview").hidden=!preview;
    if (preview) {
      const {value,label,count,axes:levels}=preview.difficulty;
      tag.src=preview.tag;
      tag.alt=value+" "+label;
      tag.title="按 "+count+" 个测试回合汇总";
      axes.src=preview.axes;
      axes.alt=["颜色","形状","方位","操作","序列","操作物体数"].map((k,i)=>k+" "+levels[i]).join("，");
      video.href=preview.video || "#introduction";
      video.textContent=preview.video ? "播放双相机示教 ↗" : "查看抓取回放 ↑";
      video.title=preview.video ? "训练分区 · 任务 0 · 示教 0" : "同一初态，分别抓取三种颜色";
    } else {
      tag.removeAttribute("src");
      axes.removeAttribute("src");
      video.removeAttribute("href");
    }
    text("count", suite.demonstrations ? suite.demonstrations.toLocaleString("en-US") + " 条示教" : "独立诊断");
    const split = {train:"训练",val:"验证",id:"分布内",test:"测试",diagnostic:"诊断"};
    text("partitions", Object.entries(suite.splits).map(([k,v])=>split[k] + " " + v).join("　·　"));
    text("example",suite.language);
    info("example").hidden = k === 0;
    text("aim", suite.aim);
    info("suite-img").src = suite.image;
    info("suite-img").alt = suite.name + " 物理仿真示例";
    text("scene-caption", k ? "默认任务 00　·　策略首帧" : "easy　·　抓取并保持");
    info("cube-details").hidden = k !== 0;
    text("availability", suite.demonstrations ?
      "示教来自训练分区。复制下方命令按任务下载，安装 sim 依赖后可重放动作。" :
      "选择诊断场景，查看指令或在 Studio 中打开任务。");
    snippet();
  }

  function selectTask(row, preview) {
    task = row.id;
    snippet();
    const position = scenes.findIndex(scene => scene.id === row.id);
    if (preview && position >= 0) {
      input = false;
      swap = false;
      changeScene(position);
      info("scene").value = position;
      info("introduction").scrollIntoView();
      info("play").focus({preventScroll:true});
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play();
      return;
    }
    info("suite-img").src = "cubes/inputs/" + pad(row.id) + ".png";
    info("suite-img").alt = row.slots.map(c => hues[c]).join("、") + "，策略的输入首帧";
    text("scene-caption", "任务 " + pad(task) + "　·　策略首帧");
    info("suites").scrollIntoView();
    info("copy-snippet").focus({preventScroll:true});
  }

  function table() {
    const body = info("table-body");
    const selected = info("hue").value;
    body.replaceChildren();
    for (const row of rows) {
      if (selected && !row.slots.includes(selected)) continue;
      const tr = body.insertRow();
      tr.insertCell().textContent = pad(row.id);
      for (const name of [...row.slots, row.target]) {
        const cell = tr.insertCell();
        const chip = document.createElement("i");
        chip.className = "dot";
        chip.style.setProperty("--accent","var(--" + palette[name] + ")");
        cell.append(chip,hues[name]);
      }
      const col = tr.insertCell();
      const b = button("50 条", () => { tab = "train"; selectTask(row, false); });
      b.setAttribute("aria-label","任务 " + pad(row.id) + " 的示教下载命令");
      col.append(b);
      const cell = tr.insertCell();
      const hasMovie = scenes.some(scene => scene.id === row.id);
      const preview = button(hasMovie ? "回放" : "首帧", () => selectTask(row, true));
      preview.setAttribute("aria-label", "任务 " + pad(row.id) + " " + preview.textContent);
      cell.append(preview, button("代码", () => selectTask(row, false)));
    }
    text("matches", body.rows.length + " / " + rows.length + " 个任务");
  }
  suites.forEach((s,i) => info("suites").append(button(s.name, () => selectSuite(i))));
  for (const c of ["red","orange","yellow","green","blue","purple"]) {
    info("hue").add(new Option(hues[c] + "色", c));
  }
  info("hue").onchange = table;
  for (const key of ["python","shell","train"]) {
    info(key + "-tab").onclick = () => { tab = key; snippet(); };
  }
  copy(info("snippet"), "copy-snippet");
  copy(info("copy-studio").previousElementSibling, "copy-studio");
  text("studio-sha", (PORTAL.studio.bytes / 1048576).toFixed(1) + " MiB　SHA-256　" + PORTAL.studio.sha256);
  const nav = Array.from(document.querySelectorAll("nav a"));
  function mark() {
    const current = nav.filter(a => document.querySelector(a.hash).getBoundingClientRect().top <= 140).pop() || nav[0];
    nav.forEach(a => a === current ? a.setAttribute("aria-current","location") : a.removeAttribute("aria-current"));
  }
  window.addEventListener("scroll", mark, {passive:true});
  selectSuite(0);
  table();
  mark();
})();
