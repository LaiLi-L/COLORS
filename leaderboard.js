"use strict";

(() => {
  const {suites, results, editions, published, schema} = COLORS_BOARD;
  const el = id => document.getElementById("board-" + id);
  const put = (id, value) => { el(id).textContent = value; };
  const tr = (en, zh) => document.documentElement.lang === "zh-CN" ? zh : en;
  const number = n => n.toLocaleString("en-US");
  const percent = (n, d) => (100 * n / d).toFixed(1) + "%";
  const protocolName = id => id === "joint" ? "Joint" : "Independent";
  const controls = [...document.querySelectorAll(".board-modes button")];
  const query = new URLSearchParams(location.search);
  const github = "https://github.com/LaiLi-L/COLORS/issues/";
  let suite = suites.find(s => s.name === (query.get("rank") || query.get("suite"))) || suites[0];
  let protocol = query.get("training") === "joint" ? "joint" : "independent";
  let edition = editions.includes(query.get("edition")) ? query.get("edition") : published.at(-1);
  let imported, request = 0;
  let artwork = null, logoRequest = 0;
  const plan = () => suite.plans[edition][protocol];
  const isCube = () => suite.name === "CUBES-COLORS";
  const title = () => [suite.title, protocolName(protocol), "v" + edition].join(" · ");
  const mainLabel = () => isCube() ? tr("Main", "主测") : tr("Held out", "留出");
  const controlLabel = () => isCube() ? tr("Swap", "换位") : tr("In distribution", "分布内");
  const make = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const link = (text, url) => {
    const a = make("a", text);
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  };
  function params(n) {
    const scale = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]].find(([d]) => n >= d);
    return scale ? Number((n / scale[0]).toPrecision(3)) + scale[1] : String(n);
  }
  function mark(target, team, image) {
    target.replaceChildren();
    if (image) {
      const icon = new Image();
      icon.alt = "";
      icon.width = icon.height = 32;
      icon.src = image;
      target.append(icon);
    } else {
      const initial = team.match(/[\p{L}\p{N}]/u)?.[0] || "+";
      target.textContent = initial.toUpperCase().slice(0, 2);
      target.dataset.tint = initial === "+" ? "0" : String(1 + initial.codePointAt(0) % 5);
    }
    if (image) delete target.dataset.tint;
  }
  function renderRows() {
    const rows = results.filter(r => r.suite === suite.name && r.edition === edition && r.protocol === protocol);
    el("rows").replaceChildren();
    for (const row of rows) {
      const entry = document.createElement("tr");
      const rank = entry.insertCell();
      rank.textContent = row.rank;
      const model = entry.insertCell();
      model.append(link(row.model, row.evidence));
      const owner = entry.insertCell();
      const identity = make("div", "");
      identity.className = "board-identity";
      const logo = make("span", "");
      logo.className = "board-mark";
      logo.setAttribute("aria-hidden", "true");
      mark(logo, row.team, row.logo_png && "data:image/png;base64," + row.logo_png);
      identity.append(logo, make("span", row.team));
      owner.append(identity);
      const size = entry.insertCell();
      size.textContent = params(row.parameters);
      size.title = number(row.parameters);
      for (const key of ["primary", "control"]) {
        const score = entry.insertCell();
        score.dataset.label = key === "primary" ? mainLabel() : controlLabel();
        score.append(make("strong", percent(row[key], suite[key])),
          make("small", number(row[key]) + " / " + number(suite[key])));
      }
      const review = entry.insertCell();
      const evidence = link("#" + row.issue + " ↗", github + row.issue);
      evidence.title = tr("Verified on ", "核验日期 ") + row.verified_on;
      review.append(evidence);
      el("rows").append(entry);
    }
    el("empty").hidden = rows.length !== 0;
    el("table").classList.toggle("is-empty", !rows.length);
    put("announcement", title() + tr(", verified results ", "，已核验成绩 ") + rows.length);
  }

  function renderDesign() {
    const n = suite.primary + suite.control;
    put("n", number(n));
    put("primary-label", mainLabel());
    put("control-label", controlLabel());
    put("primary-n", number(suite.primary));
    put("control-n", number(suite.control));
    const matrix = el("matrix");
    const unit = n === 2880 ? 24 : n === 1080 ? 10 : 1;
    const columns = n / unit;
    const width = columns === 108 ? 18 : columns === 120 ? 24 : columns / 4;
    matrix.replaceChildren();
    matrix.style.setProperty("--columns", width);
    for (let k = 0; k < columns; ++k) {
      const cell = document.createElement("i");
      if (k * unit >= suite.primary) cell.className = "comparison";
      matrix.append(cell);
    }
    matrix.title = tr(unit + (unit > 1 ? " episodes per square" : " episode per square"), "每格 " + unit + " 个回合");
    const {kept, removed, groups} = plan();
    put("description", tr(number(kept) + " demonstrations from " + number(groups) + " scenes.",
      number(kept) + " 条示教，来自 " + number(groups) + " 个初态。") + (protocol === "joint"
      ? tr(" " + number(removed) + " excluded by the holdout rules.", "按留出规则剔除 " + number(removed) + " 条。")
      : tr(" This suite only.", "仅使用当前套件。")));
    put("method", tr("Ranked by strict success on " + number(suite.primary) +
      (isCube() ? " main episodes. Swap" : " held-out episodes. In-distribution") +
      " results are shown separately. Both the process and final state must pass. Equal counts share a rank.",
      "按 " + number(suite.primary) + (isCube() ? " 个主测回合的严格成功率排名，换位" : " 个留出回合的严格成功率排名，分布内") +
      "成绩单列。操作过程和终态都要达标才算成功。成功次数相同则并列。"));
    put("example", ['import colors', '', 'plan = colors.training_plan("' + suite.name + '", "' + protocol +
      '", edition="' + edition + '")', 'plan.write("training-plan.json")', '',
      'colors.evaluate_suite(plan.suite, policy, training_plan=plan,',
      '                      policy_id=policy_sha256, out="evaluation")'].join("\n"));
  }

  function render() {
    el("suite").replaceChildren(...suites.map(s => new Option(s.title, s.name)));
    el("suite").value = suite.name;
    el("edition").replaceChildren(...editions.map(v => new Option(
      (published.includes(v) ? tr("Data v", "数据 v") : tr("Preview v", "预览 v")) + v, v)));
    el("edition").value = edition;
    el("edition").disabled = editions.length === 1;
    controls.forEach(b => b.setAttribute("aria-pressed", String(protocol === b.dataset.mode)));
    put("primary", mainLabel());
    put("control", isCube() ? controlLabel() : tr("ID", "分布内"));
    renderRows();
    renderDesign();
  }

  controls.forEach(b => { b.onclick = () => { protocol = b.dataset.mode; render(); }; });
  el("suite").onchange = () => { suite = suites.find(s => s.name === el("suite").value); render(); };
  el("edition").onchange = () => { edition = el("edition").value; render(); };
  document.addEventListener("colors:locale", render);
  el("guide").onclick = () => {
    el("rules").open = true;
    el("rules").querySelector("summary").focus({preventScroll:true});
    el("rules").scrollIntoView({block:"start"});
  };
  async function copy(button, content) {
    try {
      await navigator.clipboard.writeText(content);
      const destination = button.querySelector("span") || button;
      const old = destination.textContent;
      const done = tr("Copied", "已复制");
      if (old === done) return;
      destination.textContent = done;
      setTimeout(() => { if (destination.textContent === done) destination.textContent = old; }, 1600);
    } catch {
      window.prompt(tr("Copy this text", "复制以下内容"), content);
    }
  }
  el("share").onclick = () => {
    const search = new URLSearchParams({rank:suite.name, training:protocol, edition});
    const base = location.protocol === "file:" ? "index.html" : location.origin + location.pathname;
    copy(el("share"), base + "?" + search + "#leaderboard");
  };
  el("copy").onclick = () => copy(el("copy"), el("example").textContent);

  // Import only the public allowlist. Raw observations, paths and extra fields stay local.
  const hash = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
  function requireValue(test, en, zh) {
    if (!test) throw new Error(tr(en, zh));
  }
  function showLogo(value) {
    artwork = value;
    mark(el("mark"), el("team").value, value?.src);
    el("logo-remove").hidden = !value;
    el("logo-note").hidden = !value?.src;
    put("logo-tip", value?.loading ? tr("Preparing image…", "正在处理图片…") :
      value?.src ? tr("96 × 96 PNG · Ready to attach", "96 × 96 PNG · 可作为附件") :
      value?.checksum ? tr("Logo digest imported. Include the original attachment.", "已导入图像摘要，请随附对应图片。") :
      tr("PNG, JPEG or WebP up to 2 MB", "PNG、JPG 或 WebP，最大 2 MB"));
  }
  el("team").oninput = () => mark(el("mark"), el("team").value, artwork?.src);
  el("logo-remove").onclick = () => { ++logoRequest; showLogo(null); put("feedback", ""); };
  el("logo-save").onclick = () => {
    if (!artwork?.src) return;
    const a = document.createElement("a");
    a.download = "logo.png";
    a.href = artwork.src;
    a.click();
  };
  el("logo").onchange = async event => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    const id = ++logoRequest;
    put("feedback", "");
    showLogo({loading:true});
    try {
      if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) ||
          file.size > 2 * 1024 * 1024 || !file.size) throw new Error();
      const image = new Image();
      image.src = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      await image.decode();
      const w = image.naturalWidth, h = image.naturalHeight;
      if (Math.max(w, h) > 4096 || w * h > 8388608) throw new Error();
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 96;
      const ctx = canvas.getContext("2d");
      const scale = Math.min(96 / Math.max(w, h), 1);
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(image, Math.round((96 - w * scale) / 2), Math.round((96 - h * scale) / 2),
        Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)));
      if (!ctx.getImageData(0, 0, 96, 96).data.some((v, i) => i % 4 === 3 && v)) throw new Error();
      const src = canvas.toDataURL("image/png");
      const bytes = Uint8Array.from(atob(src.split(",")[1]), c => c.charCodeAt(0));
      const sha = await crypto.subtle.digest("SHA-256", bytes);
      const checksum = Array.from(new Uint8Array(sha), v => v.toString(16).padStart(2,"0")).join("");
      if (id === logoRequest) showLogo({src, checksum});
    } catch {
      if (id !== logoRequest) return;
      showLogo(null);
      put("feedback", tr("Choose a visible PNG, JPEG or WebP up to 2 MB and 8 megapixels.",
        "请选择 2 MB、800 万像素以内且含可见内容的 PNG、JPG 或 WebP 图片。"));
    }
  };
  function parseRun(data) {
    let card;
    if (data?.schema === schema) {
      card = data;
    } else {
      const run = data?.run, binding = run?.training;
      const total = suite.primary + suite.control;
      const [main, other] = isCube() ? ["main","swap"] : ["test","id"];
      const expected = protocol === "joint" ? suites.map(s => s.name) : [suite.name];
      requireValue(run?.suite === suite.name && binding?.suite === suite.name &&
        binding.edition === edition && binding.protocol === protocol,
        "Choose the suite, edition and protocol used in this run.", "请先选择与评测对应的套件、数据版本和协议。");
      requireValue(data.complete === true && data.completed === total && data.planned === total && data.missing === 0 &&
        run.split === null && run.paraphrases === false && run.roster === suite.roster &&
        run.observation === "rgb-proprio-language" && data.groups?.[main]?.n === suite.primary &&
        data.groups?.[other]?.n === suite.control && JSON.stringify(binding.sources) === JSON.stringify(expected),
        "Use the complete standard evaluation with the official plan.", "请导入使用标准训练清单的完整评测。");
      card = {suite:run.suite, protocol:binding.protocol, edition:binding.edition, plan:binding.checksum,
        policy:run.policy_id, results:data.results_digest, primary:data.groups[main].strict, control:data.groups[other].strict};
    }
    requireValue(card.suite === suite.name && card.protocol === protocol && card.edition === edition &&
      card.plan === plan().checksum, "The file does not match this training plan.", "这份文件与当前训练清单不一致。");
    requireValue(hash(card.policy) && hash(card.results) && ["primary","control"].every(k =>
      Number.isInteger(card[k]) && card[k] >= 0 && card[k] <= suite[k]),
      "Check the policy digest and strict success counts.", "请核对策略摘要与严格成功次数。");
    if (data.schema === schema) {
      for (const [id, key] of [["model","model"],["team","team"],["params","parameters"],["url","evidence"]]) {
        el(id).value = typeof data[key] === "string" || Number.isSafeInteger(data[key]) ? data[key] : "";
      }
      ++logoRequest;
      showLogo(hash(data.logo_sha256) ? {checksum:data.logo_sha256} : null);
    }
    return {schema, suite:suite.name, edition, protocol, plan:plan().checksum, policy:card.policy,
      results:card.results, primary:card.primary, control:card.control};
  }

  function resetFile() {
    imported = null;
    el("preview").hidden = true;
    put("feedback", "");
    put("file-label", tr("Import summary.json or report.json", "导入 summary.json 或 report.json"));
  }
  el("submit").onclick = () => {
    ++request;
    el("form").reset();
    ++logoRequest;
    showLogo(null);
    el("input").value = "";
    resetFile();
    put("track", title());
    el("dialog").showModal();
    el("dialog").scrollTop = 0;
  };
  async function readFile(file) {
    const id = ++request;
    resetFile();
    if (!file) return;
    try {
      requireValue(file.size > 0 && file.size <= 2 * 1024 * 1024,
        "Select one JSON file up to 2 MB.", "请选择一份不超过 2 MB 的 JSON 文件。");
      const raw = await file.text();
      if (id !== request) return;
      imported = parseRun(JSON.parse(raw));
      put("file-label", tr("Replace file", "更换文件"));
      put("preview", mainLabel() + "  " + imported.primary + "/" + suite.primary + "     ·     " +
        controlLabel() + "  " + imported.control + "/" + suite.control);
      el("preview").hidden = false;
    } catch (error) {
      put("feedback", error instanceof SyntaxError || error instanceof TypeError ?
        tr("Select a valid COLORS JSON file.", "请选择有效的 COLORS JSON 文件。") : error.message);
    }
  }
  el("input").onchange = e => { readFile(e.target.files[0]); e.target.value = ""; };

  function assemble() {
    const model = el("model").value.trim().normalize();
    const team = el("team").value.trim().normalize();
    const raw = el("params").value.trim();
    const evidence = el("url").value.trim();
    const parameters = Number(raw);
    const name = s => /^[\p{L}\p{M}\p{N} ._+()&/,、，·'’–-]{1,64}$/u.test(s) && /[\p{L}\p{N}]/u.test(s);
    const accepted = /^https:\/\/(?:(?:github\.com|huggingface\.co)\/[\w.-]+\/[\w.-]+(?:\/[\w.-]+)*|zenodo\.org\/records\/[1-9]\d*)\/?$/;
    requireValue(imported, "Import the evaluation file first.", "请先导入评测文件。");
    requireValue(!artwork?.loading, "Wait for the image to finish.", "请等待图片处理完成。");
    requireValue(name(model) && name(team), "Use public model and team names, up to 64 characters.",
      "请填写模型和团队的公开名称，最多 64 个字符。");
    requireValue(/^[1-9]\d*$/.test(raw) && Number.isSafeInteger(parameters),
      "Enter a positive integer parameter count.", "请输入正整数参数量。");
    requireValue(evidence.length <= 240 && accepted.test(evidence) && !/\/\.{1,2}(?:\/|$)/.test(evidence),
      "Use a public project URL without credentials, queries or fragments.", "请填写不含凭证、查询参数或锚点的公开项目链接。");
    const card = {...imported, model, team, parameters, evidence};
    if (artwork?.checksum) card.logo_sha256 = artwork.checksum;
    return card;
  }
  function prepare(action) {
    try {
      const card = assemble();
      put("feedback", "");
      action(card);
    } catch (error) {
      put("feedback", error.message);
      el("feedback").scrollIntoView({block:"nearest"});
    }
  }
  el("download").onclick = () => prepare(card => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(card,null,2)+"\n"], {type:"application/json"}));
    const a = document.createElement("a");
    a.href = url;
    a.download = "report.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  });
  el("form").onsubmit = event => {
    event.preventDefault();
    prepare(card => {
      const params = new URLSearchParams({
        title: "[Leaderboard] " + card.model + " · " + title(),
        body: "COLORS Benchmark local evaluation\n\n~~~json\n" + JSON.stringify(card) + "\n~~~\n" +
          (card.logo_sha256 ? "\nThe logo digest refers to logo.png in the attachments or the linked evidence.\n" : "")
      });
      window.open(github + "new?" + params, "_blank", "noopener,noreferrer");
    });
  };
  render();
})();
