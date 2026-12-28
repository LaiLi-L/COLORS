// The kit is embedded in the standalone page. Parse it on first use and
// decode only the geometries and file format selected for this download.
function propHex(rgb) {
  if (!rgb) return "";
  return "#" + rgb.map(v => v.toString(16).padStart(2, "0")).join("").toUpperCase();
}

function propSceneParts(data, suite, items, editor) {
  const parts = new Map(), layout = [];
  const colorsZh = {red:"红", green:"绿", blue:"蓝", orange:"橙", yellow:"黄", purple:"紫"};
  for (const o of items) {
    const model = o.shape === "cube" ? "cube-" + o.size : o.shape;
    const asset = data.models[model], color = o.color;
    const rgb = o.rgb || data.palette[color], hex = propHex(rgb);
    const key = [model, color, hex].join("/");
    if (!asset || !hex) throw new Error("Unknown scene part");
    if (!parts.has(key)) {
      const standard = suite.parts.find(p =>
        p.model === model && p.color === color && propHex(p.rgb) === hex);
      // Editor dimensions outside the registered inventory still have
      // their own geometry. Never substitute a nominal 40 mm cube.
      const item = standard || {
        id: color + "-" + hex.slice(1).toLowerCase() + "-" + model,
        name: color[0].toUpperCase() + color.slice(1) + " " + asset.name,
        zh: colorsZh[color] + "色" + asset.zh,
        model, color, rgb, size_mm: asset.size_mm
      };
      parts.set(key, {...item, qty: 0});
    }
    const part = parts.get(key);
    part.qty++;
    layout.push([o.id, part.id, color, model, hex, ...o.xy, editor ? "anchor" : "initial",
      editor?.jitter_mm ?? "", editor?.seed ?? ""]);
  }
  return {parts: [...parts.values(), ...suite.fixtures], layout, anchors: !!editor};
}

// Resolve a saved task without selecting it or changing its edit history.
function propTaskItems(ref, source) {
  if (ref.kind === "cubes" || isScene(ref)) return draftObjects(ref);
  if (!source) return extension.propItems(ref);
  if (ref.kind === "demonstration")
    return source.sections.train[ref.task_id].demos[ref.demo_id].objects;
  const row = source.sections[ref.split][ref.task_id];
  return row.variants[ref.variant].objects || row.objects;
}

function propTaskSet(data) {
  const set = taskSetConfig(), inventory = new Map(), fixtures = new Map(), layout = [];
  for (const [index, ref] of set.tasks.entries()) {
    const name = ref.kind === "cubes" ? "CUBES-COLORS" : ref.suite || catalog.name;
    const items = propTaskItems(ref, suites.find(s => s.name === name));
    const suite = data.suites[name];
    const one = propSceneParts(data, suite, items, ref.kind === "cubes" ? ref : null);
    for (const part of one.parts) {
      const previous = inventory.get(part.id);
      if (!previous || previous.qty < part.qty) inventory.set(part.id, part);
    }
    for (const row of one.layout) layout.push([index, name, ...row]);
    if (!fixtures.has(name)) fixtures.set(name, suite.markers.map(m => ({...m, suite: name})));
  }
  return {title: "COLORS", set, parts: [...inventory.values()], layout, markers: [...fixtures.values()].flat()};
}

function* propStarts(source) {
  if (!source) { yield* extension.propLayouts(); return; }
  for (const [split, entries] of Object.entries(source.sections)) {
    for (const row of entries) {
      yield [split, row.task_id, "base", "", row.objects];
      for (const [variant, option] of Object.entries(row.variants))
        if (option.objects) yield [split, row.task_id, variant, "", option.objects];
      for (const [i, d] of (row.demos || []).entries())
        yield [split, row.task_id, "demo", i, d.objects];
    }
  }
}

function propSuiteCSV(source, parts) {
  const rows = [["split","task_id","variant","demo_id","object_id","part_id","x_mm","y_mm"]];
  const ids = new Set(parts.map(p => p.id));
  for (const [split, task, variant, demo, items] of propStarts(source)) {
    for (const o of items) {
      const model = o.shape === "cube" ? "cube-" + o.size : o.shape;
      const id = o.color + "-" + propHex(o.rgb).slice(1).toLowerCase() + "-" + model;
      if (!ids.has(id)) throw new Error("Unlisted prop");
      rows.push([split, task, variant, demo, o.id, id, ...o.xy]);
    }
  }
  return propCSV(rows);
}

function propCSV(rows) {
  const field = value => {
    const s = String(value ?? "");
    return /[",\r\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  };
  // Same UTF-8 signature as the downloadable suite inventories.
  return "\ufeff" + rows.map(row => row.map(field).join(",")).join("\r\n") + "\r\n";
}

function propFiles(models, kit, format) {
  const {title, parts, layout, markers, set} = kit;
  const path = id => "models/" + id + "." + format;
  const files = new Map();
  const notes = [
    "COLORS Benchmark", set ? "Task set" : title + (layout ? " / Scene" : " / Full suite"), "",
    "Import STL at 1 unit = 1 mm. STEP stores solid geometry in millimeters.",
    "Each geometry appears once. Use parts.csv for quantities and RGB finishes.",
    "RGB is from the simulator. Check painted colors under the camera used for the task.",
    "The simulator assigns 55 g to each movable object. Weigh the finished parts.",
    "Table coordinates start at the center. X points right, Y away from the observer, Z up."
  ];
  if (!layout || set) notes.push("For each finish and shape, qty is the peak number needed at once.");
  files.set("parts.csv", propCSV([
    ["id","name","zh","color","qty","x_mm","y_mm","z_mm","model","file","rgb_hex"],
    ...parts.map(p => [p.id, p.name, p.zh, p.color, p.qty, ...p.size_mm, p.model,
      path(p.model), propHex(p.rgb)])
  ]));
  if (layout) {
    if (kit.sheet) {
      files.set("layout.html", kit.sheet);
      notes.push("Open layout.html offline. Print single-sided on A4 or US Letter at 100%.",
        "Check the 100 mm ruler first. Trim each frame and join row A above row B.",
        "用浏览器打开 layout.html，按 100% 单面打印定位纸，先核对 100 mm 标尺再拼接。");
    }
    files.set("layout.csv", propCSV([
      [...(set ? ["task_id","suite"] : []),"object_id","part_id","color","model","rgb_hex","x_mm","y_mm","position_type","jitter_mm","seed"],
      ...layout
    ]));
    if (set) {
      files.set("tasks.json", JSON.stringify(set, null, 2) + "\n");
      notes.push("Import tasks.json into Studio. task_id starts at zero and follows the order in tasks.json.",
        "For each task use the fixture group in markers.csv with the same suite as in layout.csv.");
    }
    notes.push("layout.csv lists movable object centers in the table frame.",
      kit.anchors || set
        ? "Anchor positions precede randomization. Each axis can vary by up to jitter_mm."
        : "Initial positions are the XY coordinates of the selected task or demonstration.");
  } else if ("source" in kit) {
    files.set("layouts.csv", propSuiteCSV(kit.source, parts));
    notes.push("layouts.csv maps task starts to parts. Numeric IDs start at 0. Paired tests use episode IDs.");
  }
  if (markers.length) {
    files.set("markers.csv", propCSV([
      [...(set ? ["suite"] : []),"kind","name","zh","x_mm","y_mm","size_x_mm","size_y_mm","size_z_mm"],
      ...markers.map(m => [...(set ? [m.suite] : []),m.kind, m.name, m.zh, ...m.xy_mm,
        m.size_mm[0], m.size_mm[1], m.size_mm[2]])
    ]));
    notes.push("Use the fixture centers in markers.csv. Set model bases at Z = 0.");
    if (parts.some(p => p.model === "tray"))
      notes.push("Tray opening 128 x 110 mm. Floor and walls 6 mm thick. Wall RGB #59636E.");
    if (markers.some(m => m.kind === "mark")) {
      notes.push("A mark is a flat table guide and needs no separate model.");
    }
  }
  notes.push("", "以毫米为单位导入模型。按 parts.csv 中的颜色、明度和数量备料，同一几何模型可以重复使用。",
    "桌面中心为原点，X 向右，Y 向远处，Z 向上。请在实际相机下校准涂装颜色。",
    "仿真中每件可移动物体的质量为 55 克。制作完成后请逐件称重。");
  if (set) notes.push("将 tasks.json 导入 Studio 可恢复任务集。layout.csv 的 task_id 从 0 开始，按 suite 查设施位置。");
  if (!layout) notes.push("各任务与示教的物体初态见 layouts.csv。数字编号从 0 开始，配对评测使用回合编号。");
  if (layout) notes.push(kit.anchors || set
    ? "layout.csv 记录编辑器锚点。初始化时每个坐标轴的扰动幅度见 jitter_mm。"
    : "layout.csv 记录当前任务或示教中每件物体的初态中心坐标。");
  if (markers.length) notes.push("固定设施的安装中心见 markers.csv，模型底面放在 Z = 0 处。");
  files.set("README.txt", notes.join("\r\n") + "\r\n");
  for (const id of new Set(parts.map(p => p.model))) {
    if (!/^[a-zA-Z0-9_-]+$/.test(id) || !models[id]?.[format]) throw new Error("Missing model");
    const binary = atob(models[id][format]);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    files.set(path(id), bytes);
  }
  return files;
}

// Standard ZIP32, UTF-8 filenames, uncompressed entries. Keep payloads as
// separate Blob parts so assembling the directory needs no second large buffer.
function propZip(files) {
  const encode = new TextEncoder();
  const table = new Uint32Array(256);
  for (let i = 0; i < table.length; i++) {
    let n = i;
    for (let j = 0; j < 8; j++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0);
    table[i] = n;
  }
  const body = [], directory = [];
  let offset = 0, directorySize = 0;
  for (const [filename, payload] of files) {
    const name = encode.encode(filename);
    const bytes = typeof payload === "string" ? encode.encode(payload) : payload;
    let crc = 0xffffffff;
    for (const byte of bytes) crc = (crc >>> 8) ^ table[(crc ^ byte) & 255];
    const header = new Uint8Array(30 + name.length);
    const local = new DataView(header.buffer);
    local.setUint32(0, 0x04034b50, true);
    local.setUint16(4, 20, true);
    local.setUint16(6, 0x800, true);
    local.setUint16(12, 33, true); // Fixed DOS date, 1980-01-01.
    local.setUint32(14, crc ^ 0xffffffff, true);
    local.setUint32(18, bytes.length, true);
    local.setUint32(22, bytes.length, true);
    local.setUint16(26, name.length, true);
    header.set(name, 30);
    const index = new Uint8Array(46 + name.length);
    const central = new DataView(index.buffer);
    central.setUint32(0, 0x02014b50, true);
    central.setUint16(4, 20, true);
    index.set(header.subarray(4, 30), 6);
    central.setUint32(42, offset, true);
    index.set(name, 46);
    body.push(header, bytes);
    directory.push(index);
    offset += header.length + bytes.length;
    directorySize += index.length;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, files.size, true);
  end.setUint16(10, files.size, true);
  end.setUint32(12, directorySize, true);
  end.setUint32(16, offset, true);
  return new Blob([...body, ...directory, end], {type: "application/zip"});
}

function installPropPanel() {
  const dialog = $("propDialog"), save = $("downloadProps"), list = $("propRows");
  let data, suite, title, scene, set, source, kit, format;
  function fail() {
    save.disabled = true;
    show("downloadSheet", false);
    $("propSummary").classList.add("warn");
    text("propSummary", L("Model data unavailable.", "模型数据不可用。"));
  }
  function render() {
    pressed($("propScene"), scene);
    pressed($("propSuite"), !scene && !set);
    pressed($("propSet"), set);
    text("propContext", set ? L("Task set · ", "我的任务集 · ") + taskSet.length
      : title + (comparison && scene ? " · " + comparison.active : ""));
    pressed($("propSTL"), format === "stl");
    pressed($("propSTEP"), format === "step");
    $("propSummary").classList.remove("warn");
    show("downloadSheet", false);
    list.replaceChildren();
    try {
      kit = set ? propTaskSet(data) : {title, markers: suite.markers,
        ...(scene ? propSceneParts(data, suite, objects(), editing && !isScene(draft) ? draft : null)
          : {parts: suite.parts, layout: null, source})};
      if (scene) {
        kit.episode = config().episode_id;
        kit.sheet = setupSheet(kit, chinese);
        show("downloadSheet", true);
      }
      const ids = new Set();
      let count = 0;
      for (const p of kit.parts) {
        const row = list.insertRow();
        row.dataset.model = p.model;
        row.dataset.color = p.color || "";
        row.dataset.qty = p.qty;
        const label = document.createElement("span"), chip = document.createElement("i");
        label.className = "propName";
        chip.className = "swatch";
        chip.style.background = propHex(p.rgb) || "var(--platform)";
        chip.setAttribute("aria-hidden", "true");
        label.append(chip, L(p.name, p.zh));
        row.insertCell().append(label);
        row.insertCell().textContent = p.size_mm.join(" × ");
        row.insertCell().textContent = p.qty;
        ids.add(p.model);
        count += p.qty;
      }
      list.closest(".propList").scrollTop = 0;
      const note = format === "stl" ? L("STL for 3D printing. ", "STL 用于 3D 打印。")
        : L("STEP for CAD. ", "STEP 用于 CAD。");
      const position = editing && draft.jitter_mm
        ? L("CSV lists anchors before ±" + draft.jitter_mm + " mm jitter.", "CSV 记录 ±" + draft.jitter_mm + " mm 扰动前的锚点。")
        : L("CSV includes initial object positions.", "CSV 含物体初态坐标。");
      const inventory = editing
        ? L("Choose Current scene for your edits.", "自定义道具请选「当前场景」。")
        : L("Quantities cover one task at a time.", "清单按每次搭建一个任务所需的最大数量备料。");
      text("propNote", note + (set ? L("Includes tasks.json and positions for every task.",
        "含 tasks.json 和每道题的物体坐标。") : scene ? position + L(
        " Print layout.html at 100% on A4 or US Letter.", " 用 A4 或 Letter 纸按 100% 打印 layout.html。") : inventory));
      text("propSummary", L(count + " parts · " + ids.size + (ids.size === 1 ? " model" : " models"),
        count + " 件道具 · " + ids.size + " 个模型"));
      if (!count || [...ids].some(id => !data.models[id]?.[format])) fail();
      else save.disabled = false;
    } catch { fail(); }
  }
  $("props").onclick = () => {
    const key = sceneName();
    source = suites.find(s => s.name === key);
    title = source?.title || catalog.title;
    scene = true;
    set = false;
    $("propSet").hidden = taskSet.length < 2;
    format = "stl";
    try {
      data ??= JSON.parse($("propData").textContent);
      suite = data.suites[source?.name || catalog.name];
      render();
    } catch { fail(); }
    dialog.showModal();
  };
  $("closeProps").onclick = () => dialog.close();
  window.addEventListener("hashchange", () => { if (dialog.open) dialog.close(); });
  $("propScene").onclick = () => { scene = true; set = false; render(); };
  $("propSet").onclick = () => { scene = false; set = true; render(); };
  $("propSuite").onclick = () => { scene = false; set = false; render(); };
  $("propSTL").onclick = () => { format = "stl"; render(); };
  $("propSTEP").onclick = () => { format = "step"; render(); };
  $("downloadSheet").onclick = () => {
    if (!scene || !kit?.sheet) return;
    const slug = title.replace(/[^a-zA-Z0-9_-]+/g, "-");
    downloadBlob(new Blob([kit.sheet], {type: "text/html;charset=utf-8"}), slug + "-layout.html");
  };
  save.onclick = () => {
    try {
      const bundle = propZip(propFiles(data.models, kit, format));
      const slug = title.replace(/[^a-zA-Z0-9_-]+/g, "-");
      downloadBlob(bundle, (set ? "COLORS-task-set-" : slug + (scene ? "-scene-" : "-suite-")) + format + ".zip");
    } catch { fail(); }
  };
}
installPropPanel();
