(() => {
"use strict";
const $ = id => document.getElementById(id);
// UI preferences never alter task instructions, episode IDs or exported configs.
function preference(key, value) {
  try {
    if(value===undefined)return localStorage.getItem("colors.studio."+key);
    localStorage.setItem("colors.studio."+key,value);
  } catch { /* Offline browsers may block storage. Use this page's state. */ }
}
let chinese=preference("locale")==="zh";
const L=(en,cn)=>chinese?cn:en;
const translations={
  "下载道具":"Download props",
  "道具模型":"Prop models",
  "下载范围":"Download scope",
  "当前场景":"Current scene",
  "整套套件":"Full suite",
  "模型格式":"Model format",
  "部件清单":"Parts list",
  "部件":"Part",
  "尺寸 · mm":"Size · mm",
  "数量":"Qty",
  "下载 ZIP":"Download ZIP",
  "1:1 定位纸 ↓":"1:1 sheet ↓",
  "我的任务集":"Task set",
  "导出整套任务":"Export all tasks as one JSON file",
  "导出整套":"Export set",
  "切换任务":"Switch task",
  "从套件新建任务":"New task from a suite",
  "形状":"Shape", "色调":"Shade", "操作物体":"Step object", "放置目标":"Destination",
  "步骤前移":"Move step earlier", "步骤后移":"Move step later",
  "添加步骤":"Add step", "移除步骤":"Remove step",
  "新建":"New",
  "复制当前任务":"Duplicate current task",
  "复制任务":"Duplicate",
  "将当前引用加入任务集":"Add the current reference to the task set",
  "加入任务集":"Add to set",
  "移除当前任务":"Remove current task",
  "任务动作":"Task action",
  "抓起并保持":"Pick and hold",
  "放在桌面上":"Place on table",
  "放入托盘":"Place in tray",
  "放在平台上":"Place on platform",
  "复制同一场景，生成四种动作的对照任务":"Create all four actions for this scene",
  "生成四动作对照":"Create 4 action variants",
  "查看清单与批量编辑":"View and batch edit tasks",
  "任务清单":"Task list",
  "批量编辑":"Batch edit",
  "全选":"All",
  "转为可编辑副本":"Make editable",
  "恢复原始引用":"Restore links",
  "同步当前布局":"Use current layout",
  "在「任务清单」中勾选原题，选择「转为可编辑副本」。改动一题后，可用「同步当前布局」将位置应用到物体配置相同的副本。导出整套会保存编辑结果。仅本次会话可用「恢复原始引用」找回原题。": "In Task list, select linked tasks and choose Make editable. After moving an object, choose Use current layout to match positions across compatible copies. Export set saves your edits. Restore links brings back the originals during this session.",
  "补齐四种动作":"All four actions",
  "轮换抓取目标":"All target colors",
  "所有目标 × 四种动作":"All targets × 4 actions",
  "切换动作":"Set action",
  "移除所选任务":"Remove selected tasks",
  "应用":"Apply",
  "切换任务导航": "Toggle navigation",
  "任务导航": "Task navigator",
  "工作区": "Workspace",
  "任务库": "Task library",
  "对照": "Compare",
  "任务库对照": "Library comparisons",
  "上一个场景": "Previous scene",
  "下一个场景": "Next scene",
  "选择对照场景": "Select a comparison scene",
  "改变": "Change",
  "交换 A 和 B": "Swap A and B",
  "对照变量": "Comparison variable",
  "配对指令": "Paired instructions",
  "选择指令 A": "Select instruction A",
  "选择指令 B": "Select instruction B",
  "六轴难度": "Difficulty by axis",
  "在对照中选择一个场景和要改变的条件。点击 A 或 B，检查器、导出配置和仿真跟随当前选择。示意图中的圆环标注首个目标，虚线标注落点。仿真相机画面不含这些标注。": "In Compare, choose a scene and the condition to change. Select A or B to inspect, export or simulate it. A ring marks the first target and a dashed line marks its destination. These annotations appear only in the schematic.",
  "编辑器": "Editor",
  "套件":"Suite", "起始编号":"First ID", "结束编号":"Last ID",
  "原子生成器": "Generator",
  "导入": "Import",
  "导出配置": "Export config",
  "切换属性面板": "Toggle inspector",
  "属性面板": "Inspector",
  "评测套件": "Benchmarks",
  "独立诊断": "Diagnostics",
  "桌上物体": "Scene objects",
  "＋ 添加方块": "＋ Add cube",
  "初始化": "Initialization",
  "位置种子": "Position seed",
  "更换位置种子": "Randomize the seed",
  "换种子": "New seed",
  "坐标扰动": "Position jitter",
  "坐标扰动，单位毫米": "Position jitter in millimeters",
  "等距排开": "Align",
  "打乱色序": "Shuffle colors",
  "拖动方块修改锚点。重置时两个坐标在所选范围内分别扰动。": "Drag a cube to move its anchor. Each axis varies independently on reset.",
  "场景物体": "Scene objects",
  "使用与安装": "Help & setup",
  "上一题": "Previous task",
  "分区内的任务 ID，从 0 开始": "Task ID within this split, starting at zero",
  "下一题": "Next task",
  "撤销": "Undo",
  "重做": "Redo",
  "重置": "Reset",
  "数据划分": "Dataset split",
  "自定义场景": "Custom scene",
  "编辑副本": "Edit a copy",
  "训练示教": "Demo",
  "选择训练示教": "Select a training demonstration",
  "复制取数命令": "Copy fetch command",
  "任务指令": "Instruction",
  "俯视布局": "Top view",
  "斜视图": "Angled",
  "仿真画面": "Simulation",
  "显示网格": "Show grid",
  "显示物体名称": "Show labels",
  "专注场景": "Focus scene",
  "专注场景  F": "Focus scene  F",
  "桌面坐标，横轴向右，纵轴向后，单位毫米": "Table in millimeters. X points right and Y points toward the back.",
  "示教相机": "Demo camera",
  "相机回放": "Camera playback",
  "相机视角": "Camera view",
  "双视角": "Both",
  "桌面相机": "Desk camera",
  "腕部相机": "Wrist camera",
  "回到初态": "Initial state",
  "前往末态": "Terminal state",
  "上一帧": "Previous frame",
  "下一帧": "Next frame",
  "播放速度": "Playback speed",
  "夹爪指令切换": "Gripper command changes",
  "桌面": "Table",
  "腕部": "Wrist",
  "MuJoCo 当前场景": "Current MuJoCo scene",
  "播放": "Play",
  "回放时间": "Playback time",
  "渲染初态": "Render initial state",
  "属性检查器": "Properties",
  "任务详情": "Task details",
  "复现信息": "Reproduce",
  "复制 Python 代码": "Copy Python code",
  "移除": "Remove",
  "颜色": "Color",
  "边长": "Side length",
  "边长，单位毫米": "Side length in millimeters",
  "设为抓取目标": "Set as target",
  "方向键微调 1 mm，按住 Shift 微调 10 mm。Esc 取消拖动。": "Arrow keys move 1 mm. Hold Shift for 10 mm. Esc cancels a drag.",
  "播放本地示教　▶": "Play recording  ▶",
  "运行脚本专家": "Run expert",
  "使用 COLORS Studio": "Using COLORS Studio",
  "关闭": "Close",
  "任务库使用冻结的初态和指令。任务 ID 和示教 ID 均从 0 开始，与命令行和 Python 一致。先选择分区，再输入任务 ID。换色和换位时保持方块坐标不变。": "Task IDs and demo IDs start at zero, just as in the CLI and Python API. Choose a split before entering a task ID. Changing the target or swapping colors keeps the cube positions fixed.",
  "经典套件可复制取数命令，在启动 Studio 的目录中执行。本机版读取校验过的 HDF5，可切换桌面和腕部相机，按每秒 4 帧预览。原始动作和图像保留每秒 20 步。": "For classic suites, run the copied fetch command from the Studio working directory. The local viewer reads verified HDF5 files and previews both cameras at 4 fps. Original images and actions are recorded at 20 Hz.",
  "选择方块和动作，或直接点选桌面、托盘和平台。再次点击落点可恢复抓起保持。桌面落点在两件道具中间，允许方块中心偏离 20 mm。": "Select a cube and an action or click the table, tray or platform. Click the selected destination again to switch back to holding. The table goal is halfway between the fixtures, with a 20 mm tolerance for the cube center.",
  "在任务库或对照视图中选择「编辑副本」。用「新建」按套件和编号范围复制任务。选中步骤可改变物体、落点和顺序。编辑副本与原题独立，导出整套可保存最多 256 题。": "Choose Edit a copy in Library or Compare, or use New to start from a suite and ID range. Select a step to change its object, destination or order. Export up to 256 tasks together. Copies leave the original tasks intact.",
  "本地 Studio 1.0 支持任务集和自定义放置任务。按清单顺序读取任务集：": "Local Studio 1.0 supports task sets and custom placements. Load a set in its original order.",
  "离线版支持浏览、编辑和导出。只需读取示教时可安装 data 依赖。仿真、脚本回放和原子生成器需要 sim 依赖。在源码目录运行以下命令。Windows 上可用 setup.ps1 安装。": "You can browse, edit and export offline. Install the data extra to replay demonstrations, or the sim extra for simulation, action replay and the generator. Run these commands in the project directory. On Windows you can also use setup.ps1.",
  "在俯视图中调整物体布局，切换到仿真画面查看相机视角。运行脚本专家后，可按事件回放抓取和放置过程。专家根据仿真器提供的物体位置与身份控制机械臂。": "Arrange objects in Top view and switch to Simulation for the camera view. Run the scripted expert to replay grasps and placements by event. The expert uses object positions and identities from the simulator.",
  "复制代码或命令": "Copy code or command",
  "关闭代码": "Close code"
};
const extension={};
__SERIES__
const bindings=[];
const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(walker.nextNode()){
  const node=walker.currentNode;
  if(node.parentElement.closest("script,style"))continue;
  const key=node.data.trim();
  if(Object.hasOwn(translations,key))bindings.push([node,key]);
}
for(const el of document.querySelectorAll("[title],[aria-label],[alt]")){
  for(const name of ["title","aria-label","alt"]){
    const attr=el.getAttributeNode(name);
    if(attr&&Object.hasOwn(translations,attr.value))bindings.push([attr,attr.value]);
  }
}
function localize(){
  document.documentElement.lang=L("en","zh-CN");
  $("setAction").label=L("Set action","切换动作");
  $("locale").value=L("en","zh");
  for(const [node,key] of bindings)node.nodeValue=L(translations[key],key);
  $("locale").setAttribute("aria-label",L("Interface language","界面语言"));
  $("theme").setAttribute("aria-label",L("Dark mode","深色模式"));
  $("theme").title=L("Light / dark","浅色 / 深色");
}
function setTheme(dark){
  document.documentElement.dataset.theme=dark?"dark":"light";
  $("theme").setAttribute("aria-checked",String(dark));
}
setTheme(preference("theme")!=="light");
const compactScreen=matchMedia("(max-width: 780px)");
$("initialization").open=!compactScreen.matches;
compactScreen.addEventListener("change",e=>{$("initialization").open=!e.matches;});
localize();
$("theme").onclick=()=>{
  setTheme(document.documentElement.dataset.theme!=="dark");
  preference("theme",document.documentElement.dataset.theme);
};
$("locale").onchange=()=>{
  chinese=$("locale").value==="zh";
  preference("locale",$("locale").value);
  localize();
  updateLabels();
  buildMenu();
  renderMode();
  draw();
  controls();
  transitionTask();
  updateMode();
  if(!work)msg();
  if(movie){
    verdict(movie.verdict);
    renderCommands();
    if(!$("photo").hidden)switchView(true);
  }
  text("playPause",timer===null?L("Play","播放"):L("Pause","暂停"));
};

const prefersStill=matchMedia('(prefers-reduced-motion: reduce)');
const glyphs={
 manageSet:'M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1',
 newTask:'M12 4v16M4 12h16',addTask:'M12 4v16M4 12h16',
 deleteTask:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',
 undo:'M8 5l-5 5 5 5M4 10h10a6 6 0 0 1 6 6v3',
 redo:'M16 5l5 5-5 5m4-5H10a6 6 0 0 0-6 6v3',
 leftPanel:'M3 4h18v16H3zM9 4v16',rightPanel:'M3 4h18v16H3zM15 4v16',
 back:'M15 5l-7 7 7 7',next:'M9 5l7 7-7 7',copyTask:'M15 6l3 3m-14 11 4-1L21 6l-3-3L5 16z',
 library:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 compare:'M12 3v18M8 5H3v14h5M16 5h5v14h-5M7 10l-2 2 2 2M17 10l2 2-2 2',
 flip:'M3 8h17l-4-4M21 16H4l4 4',
 edit:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10',
 load:'M4 14v5h16v-5M12 15V3m-5 5 5-5 5 5',save:'M4 14v5h16v-5M12 3v12m-5-5 5 5 5-5',
 gridToggle:'M4 4h16v16H4zM4 12h16M12 4v16',
 namesToggle:'M4 8V5h16v3m-8-3v14m-4 0h8',
 focusMode:'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 2.8q-1 .4-1 2.2m0 3h.01',
 copyCode:'M9 9h11v12H9zM6 16H4V3h11v3'
};
glyphs.openCompare=glyphs.compare;
glyphs.copyDraft=glyphs.copyCode;
glyphs.duplicateTask=glyphs.copyCode;
glyphs.saveSet=glyphs.save;
glyphs.prevScene=glyphs.back;
glyphs.nextScene=glyphs.next;
extension.icons?.(glyphs);
for(const [id,path] of Object.entries(glyphs)){
 const b=$(id); if(id==='next'||id==='back')b.textContent='';
 b.insertAdjacentHTML('afterbegin','<svg width="17" height="17" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.75"><path d="'+path+'"/></svg>');
}
function flag(button,attr){const on=button.getAttribute(attr)!=='true';button.setAttribute(attr,String(on));return on}
for(const [id,style] of [['gridToggle','no-rulers'],['namesToggle','no-labels']]){
 $(id).onclick=()=>document.body.classList.toggle(style,!flag($(id),'aria-pressed'));
}
function focusStage(){
 const enabled=flag($('focusMode'),'aria-pressed');
 document.body.classList.toggle('zen',enabled);
 $('focusMode').title=enabled?L("Exit focus  Esc","退出专注  Esc"):L("Focus scene  F","专注场景  F");
}
$('focusMode').onclick=focusStage;
document.addEventListener('keydown',e=>{
 if(drag||e.repeat||e.ctrlKey||e.altKey||e.metaKey||e.target.closest('input, select, textarea, dialog, [contenteditable]'))return;
 if(e.key.toLowerCase()==='f'||(e.key==='Escape'&&document.body.classList.contains('zen')))focusStage();
});
for(const side of ['left','right']){
 const b=$(side+'Panel');
 b.onclick=()=>{if(document.body.classList.contains('zen'))focusStage();document.body.classList.toggle('no-'+side,!flag(b,'aria-expanded'))};
}
let overhead=true, projection=studioScene(true);
function selectView(top){
  overhead=top;
  projection=studioScene(overhead);
  switchView(false);
}
$("projection").onclick=()=>selectView(!overhead&&$("photo").hidden);
let previous=null;
function transitionTask(){
 const now={task:editing?'edit':comparison?selectedCase().ref.episode_id:spec.name+split+index+'/'+demo,language:$('language').textContent,variant};
 document.body.classList.toggle('editing',editing);
 const diff=previous&&previous.task!==now.task;
 if(previous&&!prefersStill.matches&&$("language").animate){
  const ease='cubic-bezier(.2,.7,.25,1)';
  if(now.language!==previous.language)$('language').animate([{opacity:.25,transform:'translateY(3px)'},{opacity:1,transform:'none'}],{duration:155,easing:ease});
  if(diff||(!editing&&variant!==previous.variant&&[variant,previous.variant].includes('swap'))){
    $('blocks').animate([{opacity:.25},{opacity:1}],{duration:170,easing:ease});
  }
  if(diff)$('info').animate([{opacity:.36},{opacity:1}],{duration:150,easing:ease});
 }
const tree=$('sceneIndex');
tree.hidden=editing;
if(!editing){
 tree.innerHTML='<div class="sectionTitle"><h2>'+L('Scene objects','场景物体')+'</h2><span>XY · mm</span></div>';
 for(const o of objects()){
  const el=document.createElement('div'),name=document.createElement('span'),xy=document.createElement('span');
  name.textContent=(hues[o.color]?.[0]||L('Gray','灰'))+L(' ','色')+(shapes[o.shape]||o.shape);
  xy.textContent=o.xy.map(v=>Math.round(v)).join(' , ');
  const swatch=document.createElement('i');
  swatch.className='swatch';
  swatch.style.background=isCubeScene()?hues[o.color][1]:"rgb("+o.rgb.join(",")+")";
  el.append(swatch,name,xy);
  tree.append(el);
 }
}

 previous=now;
}
// Keep the selected chip in view on phones without scrolling the whole page.
function revealSelection(id){
  const rail=$(id);
  if(rail.scrollWidth<=rail.clientWidth)return;
  const selected=rail.querySelector('button[aria-pressed="true"]');
  if(!selected)return;
  const area=rail.getBoundingClientRect(), item=selected.getBoundingClientRect();
  if(item.left<area.left+6||item.right>area.right-6)
    rail.scrollLeft+=(item.left+item.right-area.left-area.right)/2;
}
$('board').addEventListener('pointerdown',e=>{if(e.target.closest('[data-block]'))$('board').classList.add('holding')});
for(const kind of ['pointerup','pointercancel','lostpointercapture'])$('board').addEventListener(kind,()=>$('board').classList.remove('holding'));

const settings = JSON.parse($("settings").textContent);
const suites = JSON.parse($("data").textContent);
const librarySuites = () => extension.library ? suites.concat(extension.library) : suites;
const catalog = JSON.parse($("pairedData").textContent);
const {studies,libraryLocations,pair}=studioComparisons(suites,settings.version);
const live = !!settings.token&&settings.physics;
const canPlay = !!settings.token&&settings.recordings;
let hues,details,labels,shapes;
function updateLabels(){
hues = {
  red:[L("Red","红"),"#e43d36"], green:[L("Green","绿"),"#0ca369"], blue:[L("Blue","蓝"),"#3069e5"],
  orange:[L("Orange","橙"),"#eb883b"], yellow:[L("Yellow","黄"),"#e7bc37"], purple:[L("Purple","紫"),"#8e58c4"]
};
details = {
  "CUBES-COLORS":{
    desc:L("Select and grasp","选色与抓取"),
    question:L("Choose a color in a fixed scene, or swap two colors while keeping the instruction fixed.","固定初态，分别指定三种颜色。换位对照保留指令，只交换目标与干扰块的颜色。"),
    path:"M3 8l9-5 9 5v10l-9 5-9-5z M3 8l9 5 9-5 M12 13v10"
  },
  colors_pairs:{
    desc:L("Pair composition","二元组合"),
    question:L("Four objects share colors and shapes. The training split excludes held-out pairs from both targets and distractors.","四个物体两两共享颜色或形状。训练集从目标和干扰物中同时排除留出的颜色与形状配对。"),
    path:"M3 3h8v8H3z M16 4a4 4 0 1 0 .1 0 M4 21l4-7 4 7z M15 15h7v7h-7z"
  },
  colors_core:{
    desc:L("Triple composition","三元组合"),
    question:L("Training includes each pair of attributes but holds out the complete combination. Compare three distractor levels in the same layout.","完整目标组合在训练中留出，二元子组合全部出现。比较同一布局下三档干扰物的影响。"),
    path:"M3 4h7v7H3z M14 4h7v7h-7z M3 15h7v7H3z M14 18h8 M18 14v8"
  },
  colors_order_language:{
    desc:L("Four-step sequences","四步排列"),
    question:L("Keep the destinations fixed and change the order of four steps. The alternate wording mentions later actions first.","四个落点保持不变，改变指定的先后顺序。另一种英文表达会先提到后执行的步骤。"),
    path:"M3 5h15l-3-3 M18 5l-3 3 M21 13H6l3-3 M6 13l3 3 M3 21h15"
  },
  colors_length:{
    desc:L("One to four steps","一步到四步"),
    question:L("Train on one or two steps. Compare short instructions with three- and four-step instructions on a shared test layout.","训练指令只有一到两步。外测使用同一初态，分别比较短指令和三到四步的长指令。"),
    path:"M3 20h18 M4 16v-3 M9 16V9 M14 16V5 M19 16V2"
  },
  colors_questions:{
    title:L("Instruction change","同图换指令"),track:L("Language","语言"),
    desc:L("Four targets per scene","每组四个目标"),
    question:L("Request four different objects in the same scene. A group passes only if all four choices are correct.","同一张桌面依次询问四个物体。四条指令全部正确才算整组通过。"),
    path:"M3 4h18v13H9l-5 4v-4H3z M7 9h10 M7 13h6"
  },
  colors_compass:{
    title:L("Destination","目标方位"),track:L("Space","空间"),
    desc:L("Ten destinations","十个目的地"),
    question:L("Move the blue cylinder to one of eight directions, the platform or the tray. The starting scene stays fixed.","物体与初态相同，让蓝色圆柱到达八个方向、台面和框内。"),
    path:"M12 2v20 M2 12h20 M8 6l4-4 4 4 M8 18l4 4 4-4 M6 8l-4 4 4 4 M18 8l4 4-4 4"
  },
  colors_twins:{
    title:L("Reference & stacking","指代与堆叠"),track:L("Reference","指代"),
    desc:L("Two operations","两步操作"),
    question:L("Move the darker red cube, then stack the cylinder on it. The initial position and movement direction vary independently.","先移动较深色的红方块，再把圆柱叠到它上面。分别改变颜色位置和移动方向。"),
    path:"M2 20l10-5 10 5-10 4z M3 12l9 4 9-4 M3 7l9-5 9 5-9 5z"
  }
};
labels = {train:L("Train","训练"),val:L("Validation","验证"),id:L("Seen","已见"),test:L("Test","测试"),diagnostic:L("Diagnostic","诊断")};
if(extension.definition)details[catalog.name]=extension.definition();
shapes = {cube:L("Cube","方块"),cuboid:L("Block","长方体"),cylinder:L("Cylinder","圆柱"),sphere:L("Sphere","球体"),triangular_prism:L("Prism","三棱柱")};
}
updateLabels();
const copy = obj => JSON.parse(JSON.stringify(obj));
const show = (id, yes) => { $(id).hidden = !yes; };
const text = (id, value) => { $(id).textContent = value; };
const pressed = (el, flag) => el.setAttribute("aria-pressed", String(!!flag));
const pad = n => String(n).padStart(2, "0");
const msg = (value="", warn=false) => {
  text("message",value); $("message").className = warn?"warn":""; show("message", !!value);
};
const ensure = (ok, hint) => { if (!ok) throw new Error(hint); };
const button = (title, fn, on, className="") => {
  const el = document.createElement("button");
  el.textContent = title; el.className = className; el.addEventListener("click",fn);
  if (on!==null) pressed(el,on);
  return el;
};
const dot = hue => {
  const el=document.createElement("i"); el.className="swatch";
  el.style.background=hues[hue][1]; return el;
};
const field = (key,value,parent="info") => {
  const dt=document.createElement("dt"), dd=document.createElement("dd");
  dt.textContent=key; dd.textContent=value; $(parent).append(dt,dd);
};
let spec=suites[0], split="test", index=0, variant="", editing=false, demo=null;
let cameraMode="desk", controlStep=0, imageIndex=-1;
let comparison=null, lastComparison=null;
let preview=null;
let draft=null, original=null, selected=0, undo=[], redo=[], drag=null;
let generation=0, work=null, movie=null, timer=null;
const current = () => spec.sections[split][index];
const isDemo = () => !!preview || (!editing && !comparison && demo!==null);
const detail = () => isDemo()?current().demos[demo]:current().variants[variant];
const sceneName = () => editing ? editableName(draft) : preview ? preview.ref.suite : comparison ? comparison.study.key : spec.name;
const isCubeScene = () => sceneName()==="CUBES-COLORS";
const draftObjects = d => isScene(d)?sceneObjects(d):d.positions_mm.map((xy,i)=>({
  id:"cube"+i,color:d.colors[i],shape:"cube",xy,size:d.sizes_mm[i]
}));
const objects = () => preview ? preview.objects : comparison ? selectedCase().objects :
  editing ? draftObjects(draft) : (detail().objects || current().objects);
const config = () => preview ? copy(preview.ref) : comparison ? copy(selectedCase().ref) : editing ? copy(draft) : isDemo() ? {
  version:settings.version,kind:"demonstration",suite:spec.name,
  task_id:index,demo_id:demo,episode_id:detail().episode_id
} : detail().ref ? copy(detail().ref) : {
  version:settings.version,kind:"registered",suite:spec.name,split,
  task_id:index,variant,episode_id:detail().episode_id
};
function buildMenu(){
  $("benchmarks").replaceChildren(); $("diagnostics").replaceChildren();
  for (const s of librarySuites()){
    const {title=s.title,desc,path}=details[s.name];
    const el=button("",()=>choose(s,s.splits.test?"test":"diagnostic",0),false,"entry");
    el.dataset.suite=s.name;el.title=desc;
    el.innerHTML='<svg viewBox="0 0 25 26" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+path+'"/></svg><span><strong></strong><small></small></span>';
    el.querySelector('strong').textContent=title;
    el.querySelector('small').textContent=desc;
    $(s.category==="benchmark"?"benchmarks":"diagnostics").append(el);
  }
  text("suiteCount",$("benchmarks").childElementCount);
  text("diagnosticCount",$("diagnostics").childElementCount);
  buildStudies();
}
function choose(s,group,id,key=null,example=null){
  spec=s; split=group; index=id; editing=false; comparison=null; preview=null;
  demo=group==="train"&&key===null?(example??0):null;
  variant=key||current().variant;
  paint();
}
function renderMode(){
  if(preview)preview.render();
  else if(comparison)renderPair();
  else if(editing)renderEditor();
  else renderCatalog();
  renderTaskSet();
}
function instruction(el, language, alternative=""){
  // Preserve every byte of the registered English instruction, including
  // punctuation. Emphasis is applied only to text nodes in the UI.
  el.classList.toggle("long",language.length>74);
  const parts=language.split(/(\s+)/), other=alternative.split(/(\s+)/);
  let first=0, tail=0;
  if(alternative){
    while(first<parts.length&&parts[first]===other[first])first++;
    while(tail<Math.min(parts.length,other.length)-first&&
      parts[parts.length-tail-1]===other[other.length-tail-1])tail++;
  }
  const nodes=parts.map((word,i)=>{
    const hue=word.toLowerCase();
    const changed=alternative&&i>=first&&i<parts.length-tail&&parts.length<26;
    if(!Object.hasOwn(hues,hue)&&!changed)return document.createTextNode(word);
    const span=document.createElement(changed?"mark":"span");
    if(Object.hasOwn(hues,hue))span.style.color="var(--"+hue+")";
    span.textContent=word;
    return span;
  });
  el.replaceChildren(...nodes);
}

// Comparison viewer. A and B are two named tasks, with one active export.
const selectedCase = () => comparison.rows[comparison.active==="A"?comparison.a:comparison.b];
function factorName(key){
  return ({
    color:L("Color","颜色"),shape:L("Shape","形状"),space:L("Destination","目的地"),
    layout:L("Position","位置"),swap:L("Color swap","换位"),target:L("Target","目标"),
    length:L("Length","长度"),order:L("Order","次序"),wording:L("Wording","措辞"),
    contrast:L("Contrast","明暗差")
  })[key];
}
function goalName(key){
  if(key.startsWith("pad"))return L("Pad ","垫 ")+key.slice(3);
  return ({
    left:L("Left","左"),right:L("Right","右"),front:L("Front","前"),behind:L("Behind","后"),
    front_left:L("Front left","左前"),front_right:L("Front right","右前"),
    back_left:L("Back left","左后"),back_right:L("Back right","右后"),
    on:L("Platform","平台"),inside:L("Tray","框内"),hold:L("Hold","保持")
  })[key]||key;
}
function firstStep(row){
  const [name,relation,anchor]=row.plan[0];
  const slot=row.objects.findIndex(o=>o.id===name);
  return {slot,object:row.objects[slot],goal:anchor.startsWith("pad")?anchor:relation};
}
const colorLabel = hue => (hues[hue]?.[0]||L("Gray","灰"))+L("","色");
const planLabel = row => row.plan.map(s=>s[2].slice(3)).join(" → ");
const brightness = row => ({near:L("Low","近似"),mid:L("Medium","中等"),far:L("High","易分")})[row.level];
const wording = row => row.ref.variant==="main"?L("Direct","直接"):L("Reversed","反转提及");
function promptLabel(row){
  const {object:o,goal,slot}=firstStep(row);
  const label=colorLabel(o.color)+L(" ","") + shapes[o.shape];
  const id=Number.isInteger(row.ref.task_id)?pad(row.ref.task_id)+" · ":"";
  if(goal.startsWith("pad"))return id+planLabel(row)+(row.ref.suite==="colors_order_language"?" · "+wording(row):"");
  if(row.ref.suite==="colors_core")return id+brightness(row)+L(" contrast","明暗差");
  if(goal==="hold")return (row.ref.variant==="swap"?L("Swap · ","换位 · "):"")+label;
  if(row.ref.suite==="colors_questions")return id+label+L(" · Slot "," · 位置 ")+(slot+1);
  return id+label+" → "+goalName(goal);
}
function sceneLabel(study,scene,i){
  const start=scene.rows[0];
  const id=String(i+1).padStart(Math.max(2,String(study.scenes.length).length),"0");
  let name=start.objects.map(o=>colorLabel(o.color)).join(" · ");
  if(study.sceneName)name=study.sceneName(scene);
  else if(study.key==="colors_core")name=start.language;
  return id+" · "+name;
}
function buildStudies(){
  document.querySelectorAll(".studyMenu").forEach(menu=>menu.replaceChildren());
  for(const study of studies.values()){
    const key=study.key, info=details[key];
    const title=study.label?.()||info?.title||study.title;
    const entry=button("",()=>openPair({study}),false,"entry");
    const name=document.createElement("strong"), count=document.createElement("small");
    name.textContent=title;
    count.textContent=study.scenes.length;
    entry.dataset.study=key;
    entry.append(name,count);
    $(study.menu||"libraryStudies").append(entry);
  }
  extension.localize?.();
  text("comparisonCount",$("libraryStudies").childElementCount);
}
function openPair(request){
  comparison=pair(request);
  lastComparison=comparison;
  preview=null;
  extension.reset?.();
  editing=false;
  paint();
}
function changePair(key){
  const {study,position,a,b,factor,active}=comparison;
  openPair({study,position,a,b,factor,active,...key});
}
function selectScene(position){
  const {study,factor}=comparison;
  if(position>=0&&position<study.scenes.length)openPair({study,position,factor});
}
function renderPair(){
  const {study,position,a,b,factor,active,rows,choices}=comparison;
  const row=selectedCase(), info=details[study.key], left=rows[a], right=rows[b];
  document.querySelectorAll("[data-study]").forEach(node=>pressed(node,node.dataset.study===study.key));
  revealSelection("comparisons");
  const same=left.scene===right.scene;
  text("title",info?.title||study.title);
  text("eyebrow",L("Compare","对照"));
  renderDifficulty(study.difficulty,info?.track);
  const picker=$("sceneSelect"), menuKey=study.key+"-"+chinese;
  if(picker.dataset.menu!==menuKey){
    picker.replaceChildren(...study.scenes.map((scene,i)=>new Option(sceneLabel(study,scene,i),i)));
    picker.dataset.menu=menuKey;
  }
  picker.value=position;
  picker.title=picker.selectedOptions[0].text;
  $("prevScene").disabled=position===0;
  $("nextScene").disabled=position+1===study.scenes.length;
  $("factors").replaceChildren();
  for(const key of new Set(choices.map(c=>c.key))){
    const control=button(factorName(key),()=>{
      if(factor!==key)changePair({factor:key,b:null});
    },factor===key);
    control.dataset.factor=key;
    $("factors").append(control);
  }
  text("changeLabel",L("Change","改变"));
  const [offset,limit]=study.range?.(a)||[0,rows.length];
  $("pickA").replaceChildren(...rows.slice(offset,limit)
    .map((item,i)=>new Option(promptLabel(item),i+offset)));
  $("pickB").replaceChildren(...choices.map(c=>{
    const item=rows[c.id];
    const prefix=study.showFactor?factorName(c.key)+" · ":"";
    return new Option(prefix+promptLabel(item), c.id);
  }));
  for(const [side,which,other] of [["A",a,b],["B",b,a]]){
    const item=rows[which];
    const select=$("pick"+side);
    select.value=which;
    select.title=item.language;
    pressed($("activate"+side),active===side);
    text("label"+side,side==="A"?L("Reference","原任务"):L("Comparison","对照任务"));
    text("split"+side,item.split==="test"&&study.key!=="CUBES-COLORS"?L("Held out","留出"):labels[item.split]);
    instruction($("language"+side),item.language,rows[other].language);
  }
  text("language",row.language);
  text("infoTitle",L("Comparison","对照详情"));
  text("activeSide",L("Selected ","选中 ")+active);
  text("question",study.description?.(factor)||info.question);
  renderDifferences(left,right);
  $("info").replaceChildren();
  field(L("Scene","场景"),same?L("Fixed","固定"):L("Changed","变化"));
  field(L("Instruction","指令"),left.language===right.language?L("Fixed","固定"):L("Changed","变化"));
  field(L("Steps","操作"),row.plan.length);
  const header=study.key+" · "+row.split+
    (Number.isInteger(row.ref.task_id)?"\ntask_id = "+row.ref.task_id:"");
  text("receipt",header+"\n"+row.ref.episode_id);
}
function renderDifferences(left,right){
  const slots=$("differences");
  slots.replaceChildren();
  const addRow=(name,a,b)=>{
    const row=document.createElement("div");
    row.classList.toggle("changed",a!==b&&!!name);
    for(const value of [name,a,b]){
      const field=document.createElement("span");
      field.textContent=value;
      row.append(field);
    }
    slots.append(row);
  };
  addRow("","A","B");
  const first=firstStep(left), second=firstStep(right);
  const {key}=comparison.study;
  if(first.goal.startsWith("pad")){
    addRow(factorName("order"),planLabel(left),planLabel(right));
    if(key==="colors_order_language")addRow(factorName("wording"),wording(left),wording(right));
    else addRow(factorName("length"),left.plan.length,right.plan.length);
  }else{
    addRow(factorName("color"),colorLabel(first.object.color),colorLabel(second.object.color));
    addRow(factorName("shape"),shapes[first.object.shape],shapes[second.object.shape]);
    addRow(L("Goal","目的地"),goalName(first.goal),goalName(second.goal));
    if(key==="colors_core")addRow(factorName("contrast"),brightness(left),brightness(right));
  }
  addRow(L("First slot","首抓位置"),first.slot+1,second.slot+1);
}
function renderDifficulty(profile, diagnostic){
  const badge=$("track"), axes=$("axes");
  axes.replaceChildren();
  axes.hidden=!profile;
  show("axisTitle",!!profile);
  badge.className=profile?profile.label:"";
  badge.textContent=profile?profile.value+" "+profile.label:diagnostic;
  badge.title="";
  if(!profile) return;
  badge.title=L("Suite difficulty across "+profile.count+" test episodes","套件难度，按 "+profile.count+" 个测试回合汇总");
  axes.setAttribute("aria-label",badge.title);
  const names=[
    [L("Color","颜色")], [L("Shape","形状")], [L("Space","方位")],
    [L("Op.","操作"),L("Operation","操作类型")], [L("Seq.","序列"),L("Sequence","序列长度")],
    [L("Count","数量"),L("Manipulated objects","操作物体数")]
  ];
  profile.axes.forEach((value,i)=>{
    const tile=document.createElement("span"), number=document.createElement("b");
    const [name,full=name]=names[i];
    tile.dataset.level=Math.round(Number(value));
    tile.title=full+" · "+value+" / 5.0";
    tile.textContent=name;
    number.textContent=value;
    tile.append(number);
    axes.append(tile);
  });
}
function renderCatalog(){
  document.querySelectorAll("[data-suite]").forEach(el=>pressed(el,el.dataset.suite===spec.name));
  revealSelection("suites");
  const row=current(), definition=details[spec.name], n=spec.splits[split];
  const cube=spec.name==="CUBES-COLORS";
  text("eyebrow",spec.category==="benchmark"?L("Benchmarks","评测套件"):L("Diagnostics","独立诊断"));
  text("title",definition.title||spec.title);
  text("infoTitle",L("Task details","任务详情"));
  text("activeSide","");
  show("differences",false);
  $("number").max=n-1; $("number").value=index; text("total",L("/ "+(n-1),"共 "+n+" 题"));
  $("back").disabled=index===0; $("next").disabled=index===n-1;
  $("splits").replaceChildren();
  for(const key of ["train","val","id","test","diagnostic"].filter(k=>Object.hasOwn(spec.splits,k))){
    let name=key==="test"&&spec.splits.id?L("Held out","留出"):labels[key];
    $("splits").append(button(name+" "+spec.splits[key],()=>choose(spec,key,0),key===split));
  }
  show("openCompare",libraryLocations.has(detail().episode_id)||!!spec.compareTraining&&split==="train");
  show("demoTools",!!row.demos);
  if(row.demos){
    const list=$("demoSelect");
    list.replaceChildren(new Option(L("Task definition","任务定义"),""));
    row.demos.forEach((d,i)=>{
      const target=d.target?" · "+hues[d.target][0]+L("","色"):"";
      const rate=d.camera_hz?" · "+d.camera_hz+" Hz":"";
      list.add(new Option("ID "+i+target+rate,i));
    });
    list.value=demo===null?"":String(demo);
  }
  text("question",definition.question);
  renderDifficulty(spec.difficulty,definition.track);
  $("info").replaceChildren();
  field(L("Objects","物体"),row.objects.length+L(""," 个")); field(L("Steps","操作"),row.steps+L(""," 步"));
  field(L("Action limit","动作上限"),row.steps*200+" × 7");
  if (cube) field(L("Reset","初态"),L("Seed ","种子 ")+(detail().seed??row.draft.seed)+" · ±10 mm");
  if (["near","mid","far"].includes(row.level)&&spec.name==="colors_core")
    field(L("Contrast","干扰程度"),({near:L("Low","近似"),mid:L("Medium","中等"),far:L("High","易分")})[row.level]);
  if (spec.demonstrations) field(L("Suite demos","套件训练示教"),spec.demonstrations.toLocaleString("en-US")+L(""," 条"));
  if (split==="train") field(L("Demos per task","每题示教"),spec.demos_per_task+L(""," 条"));
  text("receipt",spec.name+" · "+split+"\ntask_id = "+index+(isDemo()?", demo_id = "+demo:"")+"\n"+detail().episode_id);
  instruction($("language"),detail().language);
  text("queryKind",isDemo()?L("Training demo","训练示教"):variant==="swap"?L("Color swap","换位诊断"):variant==="paraphrase"?L("Reversed wording","反转提及顺序"):split==="diagnostic"?L("Diagnostic","独立诊断"):L("Registered task","注册任务"));
  $("variants").replaceChildren();
  if(!isDemo()&&Object.keys(row.variants).length>1){
    const keys=cube?[...row.draft.colors,...(row.variants.swap?["swap"]:[])]:Object.keys(row.variants);
    for(const key of keys){
      const label=hues[key]?hues[key][0]+L("","色"):({swap:L("Swap colors","换位对照"),main:L("Direct wording","直接指令"),paraphrase:L("Reversed wording","反转提及顺序")})[key];
      const el=button(label,()=>{variant=key;paint();},variant===key);
      el.dataset.variant=key;
      if(hues[key])el.prepend(dot(key));
      $("variants").append(el);
    }
  }
}
const operations={
  hold:   c=>"Pick up the "+c+" cube and hold it.",
  place:  c=>"Place the "+c+" cube on the table between the tray and the platform.",
  inside: c=>"Place the "+c+" cube in the tray.",
  on:     c=>"Place the "+c+" cube on the platform."
};
function setOperation(d,op){
  if(op==="hold")delete d.operation;
  else d.operation=op;
}
function validate(d){
  if(isScene(d))return validateScene(d);
  const expected="colors jitter_mm kind positions_mm seed sizes_mm target version";
  ensure(d&&d.kind==="cubes"&&d.version===settings.version&&Object.keys(d).filter(k=>k!=="operation").sort().join(" ")===expected,L("Incomplete or incompatible cube configuration.","方块配置字段不完整或版本不符。"));
  ensure(!Object.hasOwn(d,"operation")||(typeof d.operation==="string"&&Object.hasOwn(operations,d.operation)),L("Unknown cube action.","未知方块动作。"));
  const a=d.colors,n=a?.length,j=d.jitter_mm;
  ensure(Array.isArray(a)&&n>=1&&n<=5&&a.every(c=>typeof c==="string"&&Object.hasOwn(hues,c)),L("Choose one to five cubes from the six available colors.","颜色必须来自六色池，物体数量为 1 到 5 个。"));
  ensure(a.filter(c=>c===d.target).length===1,L("Choose a unique target color or change the target first.","目标颜色必须唯一。请更换颜色或先指定其他目标。"));
  ensure(Number.isInteger(d.seed)&&d.seed>=0&&d.seed<2147483648,L("Enter an integer from 0 to 2147483647.","请输入 0 到 2147483647 的整数种子。"));
  ensure(Number.isInteger(j)&&j>=0&&j<=30,L("Jitter must be between 0 and 30 mm.","扰动范围为 0 到 30 mm。"));
  ensure(Array.isArray(d.sizes_mm)&&d.sizes_mm.length===n&&d.sizes_mm.every(v=>Number.isInteger(v)&&v>=32&&v<=48),L("Cube sizes must be whole millimeters between 32 and 48.","每个方块边长应为 32 到 48 mm 的整数。"));
  ensure(Array.isArray(d.positions_mm)&&d.positions_mm.length===n,L("Set a position for each cube.","请为每个方块指定位置。"));
  for(let i=0;i<n;i++){
    const p=d.positions_mm[i];
    ensure(Array.isArray(p)&&p.length===2&&p.every(Number.isInteger),L("Use whole millimeters for coordinates.","坐标须为整数毫米。"));
    ensure(Math.abs(p[0])+j<=250&&p[1]>=j&&p[1]<=160-j,L("Move the cube closer to the center or reduce jitter.","超出工作区。请将方块移近桌面中央，或减小扰动。"));
    for(const [x,y] of d.positions_mm.slice(0,i)){
      ensure(Math.hypot(x-p[0],y-p[1])>=clearance(j),
        L("Keep cube centers at least ","请将方块中心间距保持在 ")+Math.ceil(clearance(j))+L(" mm apart for gripper clearance."," mm 以上，给夹爪留出空间。"));
    }
  }
}
__SCENE_EDITOR__
__TASKS__
function copyTask(){
  const source=config().episode_id;
  try{
    const d=fromSelection();
    if(!roomFor(1))return;
    begin(d);
    editorEntry.source=source;
  }catch(e){msg(e.message,true);}
}
function rememberEntry(entry,previous,slot){
  entry.redo.length=0;
  entry.undo.push({draft:copy(previous),selected:slot,step:entry.step});
  if(entry.undo.length>60)entry.undo.shift();
}
function remember(previous,slot){
  rememberEntry(editorEntry,previous,slot);
}
function restoreEdit(from,to){
  const saved=from.pop();
  if(!saved)return;
  to.push({draft,selected,step:editorEntry.step});
  editorEntry.step=saved.step;
  draft=saved.draft;
  selected=saved.selected;
  paint();
}
function change(edit,newSlot=selected){
  const next=copy(draft);
  try{edit(next);validate(next);}
  catch(e){renderEditor();draw();msg(e.message,true);return;}
  if(JSON.stringify(next)===JSON.stringify(draft)){renderEditor();return;}
  remember(draft,selected);draft=next;selected=newSlot;paint();
}
function clearance(jitter){return 85+2*Math.SQRT2*jitter;}
function align(d){
  const n=d.colors.length, pitch=Math.min(150,Math.floor((500-2*d.jitter_mm)/Math.max(1,n-1)));
  d.positions_mm=d.colors.map((_,i)=>[Math.round((i-(n-1)/2)*pitch),60]);
}
function add(){
  if(isScene(draft))return addSceneObject();
  change(d=>{
    ensure(d.colors.length<5,L("You can add up to five cubes.","最多放置五个方块。"));
    d.colors.push(Object.keys(hues).find(c=>!d.colors.includes(c)));
    d.sizes_mm.push(40);
    const j=d.jitter_mm;
    // Try gaps between existing cubes first. Adding a cube should preserve
    // previous work whenever a free position is available.
    const xs=d.positions_mm.map(([x])=>x).sort((a,b)=>a-b);
    const gaps=xs.slice(1).map((x,i)=>Math.round((xs[i]+x)/2));
    const fits=(x,y)=>d.positions_mm.every(p=>Math.hypot(x-p[0],y-p[1])>=clearance(j));
    for(const y of [60,160-j,j]){
      for(const x of gaps){
        if(fits(x,y)){d.positions_mm.push([x,y]);return;}
      }
    }
    for(const y of [60,160-j,j]){
      for(let x=-250+j;x<=250-j;x+=2){
        if(fits(x,y)){
          d.positions_mm.push([x,y]);return;
        }
      }
    }
    align(d);
  },draft.colors.length);
}
function remove(){
  if(isScene(draft))return removeSceneObject();
  change(d=>{
    ensure(d.colors.length>1,L("Keep at least one cube in the scene.","场景至少保留一个方块。"));
    for(const a of [d.colors,d.sizes_mm,d.positions_mm])a.splice(selected,1);
    if(!d.colors.includes(d.target)) d.target=d.colors.find(c=>d.colors.filter(v=>v===c).length===1);
  },Math.min(selected,draft.colors.length-2));
}
function setHue(color){
  if(isScene(draft))return change(d=>{d.colors[selected]=color;});
  change(d=>{
    const old=d.colors[selected],idx=d.colors.indexOf(color);
    if(old===color)return;
    if(idx!==-1&&(old===d.target||color===d.target))d.colors[idx]=old;
    d.colors[selected]=color;
    if(old===d.target)d.target=color;
  });
}
function renderEditor(){
  Object.assign(editorEntry,{draft,selected,undo,redo});
  const scene=isScene(draft);
  $("x").step=$("y").step=scene?"0.001":"1";
  text("add",scene?L("＋ Add object","＋ 添加物体"):L("＋ Add cube","＋ 添加方块"));
  $("undo").disabled=!undo.length; $("redo").disabled=!redo.length;
  $("undo").title=L("Undo","撤销")+"  Ctrl+Z";
  $("redo").title=L("Redo","重做")+"  Ctrl+Shift+Z";
  if(scene)return renderSceneEditor();
  const op=draft.operation||"hold";
  $("operation").value=op;
  const n=draft.colors.length, active=draft.colors[selected];
  text("eyebrow",L("Custom","自定义")); text("title",L("Cube editor","方块编辑器"));
  text("count",n+" / 5");
  $("objectList").replaceChildren();
  draft.colors.forEach((c,i)=>{
    const el=button("",()=>{selected=i;renderEditor();draw();},i===selected,"entry");
    el.dataset.object=i;
    el.dataset.number=pad(i+1);
    el.classList.toggle("goal",c===draft.target);
    const summary=document.createElement("span");
    summary.innerHTML="<strong>"+(i+1)+" · "+hues[c][0]+L("","色")+(c===draft.target?L(" · Target","　目标"):"")+"</strong><small>"+draft.sizes_mm[i]+" mm　("+draft.positions_mm[i].join(", ")+")</small>";
    el.setAttribute("aria-label",summary.querySelector("strong").textContent);
    el.append(dot(c),summary);$("objectList").append(el);
  });
  $("add").disabled=n===5; $("remove").disabled=n===1;
  revealSelection("objectList");
  $("shuffle").disabled=n===1;
  $("seed").value=draft.seed; $("jitter").value=draft.jitter_mm;
  text("noise","±"+draft.jitter_mm+" mm");
  text("objectName",pad(selected+1)+" · "+hues[active][0]+L(" cube","色方块"));
  $("colors").replaceChildren();
  for(const key of Object.keys(hues)){
    const el=button(hues[key][0],()=>setHue(key),key===active);
    el.dataset.hue=key; el.prepend(dot(key)); $("colors").append(el);
  }
  $("size").value=$("sizeNumber").value=draft.sizes_mm[selected];
  text("side",draft.sizes_mm[selected]+" mm");
  const j=draft.jitter_mm;
  $("x").min=j-250; $("x").max=250-j;
  $("y").min=j; $("y").max=160-j;
  updateCoordinates();
  pressed($("target"),active===draft.target);text("target",active===draft.target?L("✓ Current target","✓ 当前抓取目标"):L("Set as target","设为抓取目标"));
  const unique=c=>draft.colors.filter(k=>k===c).length===1;
  const needsUnique=L("Choose a color used by only one cube.","目标颜色必须唯一，请先修改重复的颜色。");
  $("target").disabled=!unique(active);
  $("target").title=unique(active)?"":needsUnique;
  if(!unique(active))text("target",L("Duplicate color","颜色重复，无法作为目标"));
  instruction($("language"),operations[op](draft.target));
  text("queryKind",L("Task ","任务 ")+pad(taskSet.indexOf(editorEntry)+1)+" · "+$("operation").selectedOptions[0].text);
  $("variants").replaceChildren();
  const label=document.createElement("span");
  label.textContent=L("Target","抓取目标");
  $("variants").setAttribute("role","group");
  $("variants").setAttribute("aria-label",label.textContent);
  $("variants").append(label);
  for(const c of new Set(draft.colors)){
    const el=button(hues[c][0],()=>change(d=>{d.target=c;},draft.colors.indexOf(c)),c===draft.target);
    el.dataset.target=c;
    el.disabled=!unique(c);
    el.title=el.disabled?needsUnique:L("Pick up the "+c+" cube","抓起"+hues[c][0]+"色方块");
    el.prepend(dot(c));$("variants").append(el);
  }
}
function updateCoordinates(){
  const [x,y]=draft.positions_mm[selected];
  $("x").value=x; $("y").value=y;
  const row=$("objectList").querySelector('[data-object="'+selected+'"] small');
  if(row)row.textContent=isScene(draft)?x+", "+y+" mm":draft.sizes_mm[selected]+" mm　("+x+", "+y+")";
}

function draw(previewSize){
  const cube=isCubeScene();
  const pads=sceneArena(sceneName())==="pads";
  const arena=cube?"cubes":pads?"pads":"station";
  const words={tray:L("Tray","托盘"),platform:L("Platform","平台"),center:L("Center","中心标记"),table:L("Table","桌面")};
  const names=(o,i,accessible)=>{
    const c=colorLabel(o.color);
    if(accessible)return cube?L("Cube ","方块 ")+(i+1)+L(", ","，")+c:objectLabel(draft,i);
    if(editing)return pad(i+1)+"  "+c;
    return cube?c:shapes[o.shape];
  };
  const illustrable=items=>items.map(o=>({...o,rgb:cube?hues[o.color][1].slice(1).match(/../g).map(x=>parseInt(x,16)):o.rgb}));
  const surface=id=>projection.grid(editing,draft?.jitter_mm||0,id,arena)+projection.fixtures(arena,words,id);
  if(comparison){
    let hasDestination=false;
    for(const side of ["A","B"]){
      const row=comparison.rows[side==="A"?comparison.a:comparison.b];
      const view=$("view"+side);
      const changed=view.dataset.episode!==row.ref.episode_id;
      view.dataset.episode=row.ref.episode_id;
      const {slot,goal}=firstStep(row);
      hasDestination ||= !!catalog.goals[goal];
      view.innerHTML=surface(side)+projection.actors(illustrable(row.objects),{
        arena,focus:slot,goal:catalog.goals[goal],description:names
      });
      if(changed&&!prefersStill.matches&&view.animate){
        view.animate([{opacity:.44},{opacity:1}],{duration:210,easing:"cubic-bezier(.2,.7,.25,1)"});
      }
    }
    text("viewNote",factorName(comparison.factor));
    text("legend",L("Ring · First target","圆环 · 首个目标")+
      (hasDestination?L("     Dashed line · Destination","　虚线 · 落点"):""));
    return;
  }
  $("fixtures").innerHTML=surface(preview?"train":"main");
  $("destinations").innerHTML=editing&&cube?projection.destinations(
    draft.operation,words,draft.positions_mm[draft.colors.indexOf(draft.target)]):"";
  const overlay=preview?.overlay||(!editing&&spec.overlay?.(detail()));
  const scene=objects(), options={arena,editing,selected,dragging:!!drag,
    target:editing&&cube?draft.colors.indexOf(draft.target):-1,description:names,...overlay,
    ...(editing&&!cube?{...sceneOverlay(draft),fixedParts:sceneRules.fixtures[arena]}:{})};
  if(editing&&Number.isFinite(previewSize))scene[selected].size=previewSize;
  $("blocks").innerHTML=projection.actors(illustrable(scene),options);
  text("viewNote",editing?(cube?L("Anchors · mm","锚点 · mm"):L("Start · mm","初态 · mm")):L("Fixed start","固定初态"));
  if(overlay)text("legend",L("Ring · Target     Dashed line · Destination","圆环 · 目标　虚线 · 落点"));
  else if(editing){
    const [x,y]=draft.positions_mm[selected];
    text("legend",pad(selected+1)+"     X "+x+"     Y "+y+" mm     ·     "+
      (cube?L("Jitter ","扰动 ")+"±"+draft.jitter_mm+" mm":stepLabel(draft,draft.steps[editorEntry.step][1])));
  }
  else text("legend",cube?L("Pick up and hold","抓起并保持"):L("Scene layout · Schematic","布局示意图"));
}
function chooseGoal(e){
  const goal=e.target.closest("[data-goal]");
  if(!editing||!goal||drag)return;
  if(e.type==="keydown"&&e.key!=="Enter"&&e.key!==" ")return;
  e.preventDefault();
  e.stopPropagation();
  const op=goal.dataset.goal;
  change(d=>setOperation(d,op===d.operation?"hold":op));
  if(e.type==="keydown")$("destinations").querySelector('[data-goal="'+op+'"]')?.focus({preventScroll:true});
}
for(const event of ["click","keydown"])$("destinations").addEventListener(event,chooseGoal);
function cursor(event){
  const point=new DOMPoint(event.clientX,event.clientY).matrixTransform($("board").getScreenCTM().inverse());
  return projection.ground(point.x,point.y);
}
$("board").addEventListener("pointerdown",e=>{
  const block=e.target.closest("[data-block]");
  if(!editing||!block||e.button!==0||drag)return;
  e.preventDefault();
  if(document.activeElement?.matches("input"))document.activeElement.blur();
  const i=Number(block.dataset.block), [x,y]=cursor(e), [a,b]=draft.positions_mm[i];
  drag={start:copy(draft),index:i,pointer:e.pointerId,dx:x-a,dy:y-b,previous:selected};
  selected=i;$("board").setPointerCapture(e.pointerId); msg(); renderEditor(); draw();
});
$("board").addEventListener("pointermove",e=>{
  if(!drag||drag.pointer!==e.pointerId)return;
  const [x,y]=cursor(e), d=copy(draft), j=d.jitter_mm||0;
  d.positions_mm[drag.index]=[
    Math.min(250-j,Math.max(j-250,Math.round(x-drag.dx))),
    Math.min(160-j,Math.max(isScene(d)?-160:j,Math.round(y-drag.dy)))];
  try{validate(d);}catch(err){
    const [u,w]=d.positions_mm[drag.index];
    const nearest=Math.min(...d.positions_mm.flatMap(([a,b],i)=>i===drag.index?[]:[Math.hypot(a-u,b-w)]));
    text("legend",isScene(d)?err.message:L("Spacing ","中心间距 ")+Math.round(nearest)+" mm  ·  "+L("Minimum ","至少 ")+Math.ceil(clearance(j))+" mm");
    $("legend").classList.add("blocked");
    return;
  }
  $("legend").classList.remove("blocked");
  draft=d;msg();draw();updateCoordinates();
});
function endDrag(e){
  if(!drag||drag.pointer!==e.pointerId)return;
  $("legend").classList.remove("blocked");
  const last=drag;drag=null;
  if($("board").hasPointerCapture(e.pointerId))$("board").releasePointerCapture(e.pointerId);
  if(e.type==="pointercancel"){draft=last.start;selected=last.previous;}
  else if(JSON.stringify(draft)!==JSON.stringify(last.start))remember(last.start,last.previous);
  paint();
  focusCube();
}
for(const e of ["pointercancel","pointerup","lostpointercapture"])$("board").addEventListener(e,endDrag);
function focusCube(){
  $("board").querySelector('[data-block="'+selected+'"]')?.focus({preventScroll:true});
}
function stop(){
  if(timer!==null)cancelAnimationFrame(timer);
  timer=null; text("playPause",L("Play","播放"));
}
function switchView(camera){
  if(!camera)stop();
  show("photo",camera); show("table",!camera&&!comparison);show("pairView",!camera&&!!comparison);
  pressed($("layout"),!camera&&overhead);pressed($("projection"),!camera&&!overhead);pressed($("camera"),camera);
  if(camera){
    const rate=movie.fps+" fps · ";
    const recorded=movie.source==="recording";
    text("viewNote",recorded?rate+L("Recording","示教实录"):movie.actions?rate+L("Simulation","仿真回放"):L("MuJoCo · Initial state","MuJoCo · 初态"));
    text("legend",recorded?L("Cameras "+movie.camera_hz+" Hz · Controls "+movie.control_hz+" Hz","双相机 "+movie.camera_hz+" Hz · 控制 "+movie.control_hz+" Hz"):
      movie.actions?movie.actions+L(" controls · 20 Hz"," 个控制步 · 20 Hz"):L("Seed and jitter applied","已应用种子与位置扰动"));
    selectCamera(cameraMode);
  }else draw();
}
function paint(){
  generation++; stop();movie=null; work=null;drag=null;msg();
  $("legend").classList.remove("blocked");
  $("variants").removeAttribute("role");
  $("variants").removeAttribute("aria-label");
  for(const id of ["frame","wristFrame"])$(id).removeAttribute("src");
  show("verdict",false);show("timeline",false);show("wristPane",false);
  $("commandChanges").replaceChildren();toggleCommands(false);
  const paired=!!comparison, inCompare=paired||!!preview, library=!editing&&!inCompare;
  document.body.classList.toggle("comparing",paired);
  ["suites","picker","splits"].forEach(id=>show(id,library));
  ["scenePicker","compareTools","differences"].forEach(id=>show(id,paired));
  show("comparisons",inCompare);
  show("protocol",!editing);
  show("prompt",!paired);
  show("track",!editing);
  const custom=editing&&isScene(draft);
  document.body.classList.toggle("sceneEditing",custom);
  ["sceneTools","objectEditor","editHistory"].forEach(id=>show(id,editing));
  ["editMode","operation","initialization","sizeRow","size"].forEach(id=>show(id,editing&&!custom));
  ["stepTools","sceneProps"].forEach(id=>show(id,custom));
  ["copyTask","openCompare","demoTools","streams"].forEach(id=>show(id,false));
  pressed($("edit"),editing);pressed($("library"),library);pressed($("compare"),inCompare);
  extension.paint?.();
  renderMode();
  show("copyTask",!editing);
  text("copyTask",comparison?L("Edit "+comparison.active+" copy","编辑 "+comparison.active+" 副本"):L("Edit a copy","编辑副本"));
  if(preview)revealSelection("comparisons");
  switchView(false);controls();
  transitionTask();
}
function controls(){
  const save=Array.from($("save").childNodes).find(n=>n.nodeType===Node.TEXT_NODE);
  save.nodeValue=comparison?L("Export ","导出 ")+comparison.active:L("Export config","导出配置");
  text("layout",L("Top view","俯视图"));
  text("camera",movie?.source==="recording"?L("Recording","示教画面"):L("Simulation","仿真画面"));
  $("camera").disabled=!movie&&!live;
  show("camera",live||!!movie||canPlay&&isDemo());
  $("run").classList.toggle("primary",live);
  $("render").disabled=!live||!!work;
  $("run").disabled=!!work;
  show("recording",canPlay&&isDemo());
  $("recording").disabled=!!work;
  const suffix=comparison?" · "+comparison.active:"";
  text("run",work?L("Running…","正在运行…"):(live?L("Run expert","运行脚本专家")+suffix+"  ▶":L("Simulation setup","本机仿真指南")));
  text("render",L("Render initial state","渲染初态")+suffix);
  if(editing){
    if(isScene(draft)){
      text("runHint",live?L("Run all steps from these coordinates.","从当前坐标开始，依次执行全部步骤。"):
        L("Export this scene to run it in local Studio 1.0.","导出场景后可在本机 Studio 1.0 中运行。"));
      return;
    }
    text("runHint",live?L("Run this task with the selected seed and jitter.","按当前种子和扰动执行此任务。"):
      draft.operation&&draft.operation!=="hold"?L("Placement tasks run in local Studio 1.0.","放置任务可在本地 Studio 1.0 运行。"):L("Run the exported task in local Studio.","可在本地 Studio 运行导出的任务。"));
    return;
  }
  if(preview){text("runHint",preview.hint());return;}
  if(comparison){
    text("runHint",live?L("The expert runs on the selected task.","脚本专家会执行选中的任务。"):
      L("Export A or B and run it in local Studio.","导出 A 或 B，在本机 Studio 中运行仿真。"));
    return;
  }
  text("runHint",isDemo()?(canPlay?(live?L("Switch between both recorded cameras. Running the expert starts a separate simulation.","实录读取已下载的 HDF5，可切换相机。脚本专家会重新执行仿真。"):L("Play a local HDF5 recording without simulation. Install the sim extra to run the expert.","实录读取本地 HDF5，无需仿真器。安装 sim 依赖可运行脚本专家。")):L("This is the recorded start and instruction. Open local Studio to play a downloaded demo.","显示记录的初态和指令。用本机版打开已下载的双相机示教。")):
    live?L("Run once from this start. The trajectory and final state are checked separately.","从当前初态执行一次，单独检查操作过程和终态。"):L("Edit and export offline. Robot simulation requires a local installation.","离线版支持编辑与导出。运行机械臂需要本地仿真环境。"));
}
// The cursor is a control step. Images have a different clock and are only
// advanced once their own timestamp has actually been reached.
function selectCamera(mode){
  cameraMode=mode;
  for(const id of ["desk","wrist","both"])pressed($(id),id===mode);
  $("views").classList.toggle("dual",mode==="both");
  show("wristPane",mode==="both");
  $("frame").alt=mode==="wrist"?L("Wrist camera","腕部相机"):L("Desk camera","桌面相机");
  imageIndex=-1;
  seek(controlStep);
}
function commandLabel(value){
  return value>0?L("Close","闭合"):value<0?L("Open","张开"):L("Neutral","中立");
}
function toggleCommands(open){
  $("commandToggle").setAttribute("aria-expanded",String(open));
  show("commandChanges",open);
}
function renderCommands(){
  const changes=movie.command_steps;
  $("commandChanges").replaceChildren();
  show("commandToggle",changes.length>0);
  text("commandToggle",L("Changes","指令切换")+" · "+changes.length);
  $("commandToggle").title=L("Locate changes in the gripper command","定位夹爪开闭指令的切换时刻");
  for(const step of changes){
    const name=commandLabel(movie.gripper_commands[step]);
    const label=name+" · "+L("Step ","步 ")+step+" · "+(step/movie.control_hz).toFixed(2)+" s";
    const el=button(label,()=>jump(step),null);
    el.dataset.commandStep=step;
    $("commandChanges").append(el);
  }
  $("opening").title=L("Measured jaw opening before the command","发出本步指令前的夹爪实测开口");
  $("action").title=L("Positive commands close the gripper. Negative commands open it.","夹爪控制指令，正值闭合，负值张开");
}
function seek(step){
  if(!movie)return;
  const hz=movie.control_hz, stride=hz/movie.fps;
  controlStep=Math.min(movie.actions,Math.max(0,Math.round(step)));
  // Keep the original frame scale on the slider, with control-step increments.
  $("time").value=controlStep/stride;
  const pos=Math.floor(controlStep/stride);
  if(imageIndex!==pos){
    imageIndex=pos;
    $("frame").src=(cameraMode==="wrist"?movie.wrist:movie.frames)[pos];
    if(cameraMode==="both")$("wristFrame").src=movie.wrist[pos];
    const captured=movie.frame_steps[pos];
    const label=!movie.actions?L("Initial state","初态"):L("Image ","图像 ")+(pos+1)+"/"+movie.frames.length;
    text("frameStamp",label+" · "+(captured/hz).toFixed(2)+" s");
    $("frameStamp").dataset.step=captured;
  }
  const terminal=controlStep===movie.actions, value=movie.gripper_commands[controlStep];
  const command=terminal?L("Terminal · no action","末态 · 无动作"):
    L("Cmd ","指令 ")+commandLabel(value)+" "+(value>0?"+":"")+value.toFixed(2);
  const stepLabel=L("Step ","步 ")+controlStep;
  text("action",stepLabel+" · "+command);
  const gap=L("Gap ","开口 ")+movie.opening_mm[controlStep].toFixed(1)+" mm";
  text("opening",gap);
  if(!movie.actions)$("frameStamp").textContent=L("Initial state","初态")+" · "+gap;
  const now=(controlStep/hz).toFixed(2);
  text("stamp",now+" / "+(movie.actions/hz).toFixed(2)+" s");
  $("time").setAttribute("aria-valuetext",stepLabel+" · "+now+" s");
  $("time").dataset.step=controlStep;
  $("firstFrame").disabled=$("prevFrame").disabled=controlStep===0;
  $("lastFrame").disabled=$("nextFrame").disabled=terminal;
  for(const el of $("commandChanges").children){
    const on=Number(el.dataset.commandStep)===controlStep;
    if(on!==el.hasAttribute("aria-current")){
      if(on)el.setAttribute("aria-current","true");
      else el.removeAttribute("aria-current");
    }
  }
}
function jump(step){
  stop();
  seek(step);
}
function stepImage(direction){
  const stride=movie.control_hz/movie.fps;
  const index=controlStep/stride;
  jump((direction>0?Math.floor(index)+1:Math.ceil(index)-1)*stride);
}
function playback(){
  if(!movie||!movie.actions)return;
  if(timer!==null){stop();return;}
  if(controlStep===movie.actions)seek(0);
  text("playPause",L("Pause","暂停"));
  const origin=performance.now(), start=controlStep, rate=movie.control_hz*Number($("speed").value);
  function tick(now){
    const step=start+Math.floor(Math.max(0,now-origin)*rate/1000);
    if(step!==controlStep)seek(step);
    if(controlStep===movie.actions)stop();
    else timer=requestAnimationFrame(tick);
  }
  timer=requestAnimationFrame(tick);
}
function verdict(v){
  const box=$("verdict");box.replaceChildren();show("verdict",!!v);
  if(!v)return;
  const badge=document.createElement("strong");
  badge.textContent=v.strict?L("Strict pass","严格通过"):L("Failed","未通过");badge.className=v.strict?"":"fail";
  box.append(badge);
  const stats=document.createElement("p");
  stats.textContent=[[L("First grasp","首抓"),v.first_correct],[L("Process","过程"),v.process],[L("Final state","终态"),v.final]].map(([label,val])=>label+(val?" ✓":" ×")).join("　");
  box.append(stats);
  const kinds={contact:L("Contact","接触"),lift:L("Lift","抓起"),release:L("Release","释放"),stable_place:L("Settled","放稳")};
  for(const event of v.events.filter(e=>e.event!=="contact").slice(0,16)){
    const el=button((kinds[event.event]||event.event)+" "+event.t.toFixed(2)+"s",()=>{
      switchView(true);jump(event.frame??Math.round(event.t*movie.control_hz));
    },null);
    box.append(el);
  }
}
async function run(play,recording=false){
  if(recording?!canPlay:!live){$("guide").showModal();return;}
  if(work)return;
  const stamp=++generation,task=config();
  work=stamp;controls();stop();msg(recording?L("Checking the local HDF5 recording…","正在校验并读取本地 HDF5…"):play?L("Running the expert. Replay by event when complete.","正在执行脚本专家，完成后可按事件回放。"):L("Rendering the initial state…","正在渲染当前初态…"));
  const headers={"X-Colors-Token":settings.token,"Content-Type":"application/json"};
  try{
    const req=await fetch(recording?"/api/recording":play?"/api/simulate":"/api/render",{method:"POST",headers,body:JSON.stringify(task)});
    let result=await req.json();
    ensure(req.ok&&result.job,result.error||L("Could not submit task.","无法提交任务。"));
    const job=result.job,start=Date.now();
    while(stamp===generation){
      await new Promise(resolve=>setTimeout(resolve,450));
      if(stamp!==generation)return;
      const r=await fetch("/jobs/"+job,{headers});
      result=await r.json();ensure(r.ok,result.error||L("Simulation failed.","仿真失败。"));
      if(!result.pending)break;
      ensure(Date.now()-start<600000,L("Timed out. Check the local terminal for details.","等待超时。请在本地终端查看运行状态。"));
    }
    if(stamp!==generation)return;
    ensure(result.language===$("language").textContent&&(!task.episode_id||task.episode_id===result.episode_id),L("The result belongs to a different task.","结果与当前题目不一致。"));
    stop();movie=result;cameraMode="desk";controlStep=0;msg();
    $("time").max=movie.frames.length-1;
    $("time").step=movie.fps/movie.control_hz;
    show("streams",!!movie.wrist);$("photo").classList.toggle("hasRecording",recording);
    show("timeline",!!movie.actions);toggleCommands(false);renderCommands();
    switchView(true);verdict(movie.verdict);
    $("photo").focus({preventScroll:true});
    $("photo").scrollIntoView({block:"nearest"});
    if(play)playback();
  }catch(e){ if(stamp===generation)msg((recording?L("Cannot read the recording.","无法读取实录。"):L("Simulation did not finish.","无法完成仿真。"))+e.message,true); }
  finally{if(work===stamp){work=null;controls();}}
}

function importConfig(data,checkOnly=false){
  if(extension.restore?.(data,checkOnly))return;
  if(data?.kind==="cubes"||isScene(data)){
    validate(data);
    if(!checkOnly){
      ensure(taskSet.length<maxTasks,L("This task set is full.","任务集已满。"));
      begin(data);
    }
    return;
  }
  if(data?.kind==="demonstration"){
    const s=suites.find(x=>x.name===data.suite);
    const d=s?.sections.train?.[data.task_id]?.demos?.[data.demo_id];
    ensure(data.version===settings.version&&Object.keys(data).sort().join(" ")==="demo_id episode_id kind suite task_id version"&&
      Number.isInteger(data.task_id)&&Number.isInteger(data.demo_id)&&d&&typeof data.episode_id==="string"&&d.episode_id===data.episode_id,
      L("Demo reference does not match the training catalog.","示教引用与当前训练清单不符。"));
    if(!checkOnly)choose(s,"train",data.task_id,null,data.demo_id);
    return;
  }
  ensure(data&&data.kind==="registered"&&data.version===settings.version&&
    Object.keys(data).sort().join(" ")==="episode_id kind split suite task_id variant version",L("Choose a task or task set exported by Studio.","请选择 Studio 导出的任务或任务集 JSON。"));
  const s=librarySuites().find(x=>x.name===data.suite);
  ensure(s&&typeof data.split==="string"&&Object.hasOwn(s.sections,data.split)&&Number.isInteger(data.task_id),L("Unknown suite, split or task ID.","套件、划分或题号不存在。"));
  const t=s.sections[data.split][data.task_id];
  ensure(t&&!t.variants.main?.ref&&typeof data.variant==="string"&&Object.hasOwn(t.variants,data.variant)&&
    t.variants[data.variant].episode_id===data.episode_id,L("Configuration does not match this task version.","配置与当前版本的任务摘要不符。"));
  if(!checkOnly)choose(s,data.split,data.task_id,data.variant);
}
function importSet(data){
  ensure(data.version===setVersion&&Object.keys(data).sort().join(" ")==="kind tasks version"&&
    Array.isArray(data.tasks)&&data.tasks.length>=1&&data.tasks.length<=maxTasks,
    L("Expected a set of 1–256 tasks.","任务集须含 1 到 256 题。"));
  const entries=data.tasks.map((row,i)=>{
    try{
      ensure(new Blob([JSON.stringify(row)]).size<=4096,L("Task exceeds 4 KiB.","单题超过 4 KiB。"));
      importConfig(row,true);
      return taskEntry(row);
    }catch(err){throw new Error(L("Task ","任务 ")+(i+1)+" · "+err.message);}
  });
  if(taskSet.length&&!freshStart()&&!window.confirm(L("Replace the current task set? Unsaved changes will be lost.","替换当前任务集？尚未导出的更改会丢失。")))return false;
  taskSet=entries;
  starter=null;
  editorEntry=entries.find(e=>e.draft)||null;
  activateTask(entries[0]);
  return true;
}
$("load").onclick=()=>$("upload").click();
$("upload").onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
    ensure(file.size<=1048576,L("Task set exceeds 1 MiB.","任务集超过 1 MiB。"));
    const data=JSON.parse(await file.text());
    if(data?.kind==="task_set"){
      if(!importSet(data))return;
    }else{
      ensure(file.size<=4096,L("Configuration exceeds 4 KiB.","配置大小不能超过 4 KiB。"));
      importConfig(data);
    }
    msg(L("Imported ","已导入 ")+file.name);
  }catch(err){msg(L("Import failed.","导入失败。")+err.message,true);}
  finally{e.target.value="";}
};
function downloadBlob(blob,name){
  const url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}
function exportJson(data,name){
  downloadBlob(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}),name);
}
$("save").onclick=()=>exportJson(config(),"task.json");
const taskSetConfig=()=>({
  version:setVersion,kind:"task_set",tasks:taskSet.map(e=>e.draft||e.ref)
});
$("saveSet").onclick=()=>exportJson(taskSetConfig(),"tasks.json");
async function copyText(code,hint){
  try{await navigator.clipboard.writeText(code);msg(hint);}
  catch{ text("code",code);$("codeDialog").showModal(); }
}
$("copyCode").onclick=()=>{
  if(preview){copyText(preview.code,L("Python code copied.","已复制 Python 代码。"));return;}
  if(isDemo()&&spec.demoCode){
    copyText(spec.demoCode(index,demo),L("Python code copied.","已复制 Python 代码。"));return;
  }
  const code=isDemo()?"import colors\n\nsuite = colors.load("+JSON.stringify(spec.name)+", split=\"train\")\n"+
    "task = suite.get_demo_task("+index+", "+demo+")\nprint(task.language)\n"+
    "sample = suite.get_demo("+index+", "+demo+", wrist=True)\nprint(sample[\"actions\"].shape)":
    "import colors\n\ntask = colors.load_task("+JSON.stringify(config(),null,4)+")\nwith colors.make(task) as env:\n    obs, info = env.reset()\n    print(obs[\"language\"])";
  copyText(code,L("Python code copied.","已复制 Python 代码。"));
};
$("copyDraft").onclick=()=>$("copyCode").click();
function copyFetch(suite,task){
  return copyText("colors-bench fetch --suite "+suite+" --task-id "+task,
    L("Fetch command copied. Run it from the Studio working directory.","已复制取数命令。请在启动 Studio 的目录里运行。"));
}
$("fetchCode").onclick=()=>copyFetch(spec.name,index);
$("demoSelect").onchange=e=>{demo=e.target.value===""?null:Number(e.target.value);paint();};
$("closeCode").onclick=()=>$("codeDialog").close();
$("library").onclick=()=>{
  if(comparison||editing||preview){editing=false;comparison=null;preview=null;paint();}
};
$("compare").onclick=()=>{
  if(comparison||preview)return;
  if(!extension.resume?.())openPair(lastComparison||{study:extension.initial||studies.values().next().value});
};
$("openCompare").onclick=()=>{
  if(split==="train"&&spec.compareTraining)return spec.compareTraining(index,demo??0);
  openPair(libraryLocations.get(detail().episode_id));
};
$("prevScene").onclick=()=>selectScene(comparison.position-1);
$("nextScene").onclick=()=>selectScene(comparison.position+1);
$("sceneSelect").onchange=e=>selectScene(Number(e.target.value));
$("activateA").onclick=()=>{if(comparison.active!=="A")changePair({active:"A"});};
$("activateB").onclick=()=>{if(comparison.active!=="B")changePair({active:"B"});};
$("flip").onclick=()=>changePair({a:comparison.b,b:comparison.a});
$("pickA").onchange=e=>changePair({a:Number(e.target.value),b:null,active:"A"});
$("pickB").onchange=e=>changePair({b:Number(e.target.value),active:"B"});
$("edit").onclick=()=>{
  if(editing)return;
  const source=config().episode_id;
  if(editorEntry&&(editorEntry.source===source||taskSet.length===maxTasks||(!comparison&&!preview&&
    spec.name==="CUBES-COLORS"&&!isScene(editorEntry.draft))))return activateTask(editorEntry);
  const previous=taskSet.slice().reverse().find(e=>e.source===source);
  if(previous)return activateTask(previous);
  copyTask();
};
$("copyTask").onclick=copyTask;
$("back").onclick=()=>{if(index>0)choose(spec,split,index-1);};
$("next").onclick=()=>{if(index+1<spec.splits[split])choose(spec,split,index+1);};
$("number").onchange=e=>{
  const n=e.target.valueAsNumber;
  if(Number.isInteger(n)&&n>=0&&n<spec.splits[split])choose(spec,split,n);
  else{e.target.value=index;msg(L("Valid task IDs in this split are 0 to ","当前分区的任务 ID 范围为 0 至 ")+(spec.splits[split]-1)+"。",true);}
};
$("number").onkeydown=e=>{if(e.key==="Enter")e.target.blur();};
$("add").onclick=add; $("remove").onclick=remove;
$("align").onclick=()=>change(align);
$("roll").onclick=()=>change(d=>{d.seed=(d.seed+1)%2147483648;});
$("shuffle").onclick=()=>change(d=>{
  const before=d.colors.join();
  for(let i=d.colors.length-1;i>0;i--){
    const j=Math.floor(Math.random()*(i+1));
    [d.colors[i],d.colors[j]]=[d.colors[j],d.colors[i]];
  }
  if(d.colors.join()===before)d.colors.push(d.colors.shift());
});
$("seed").onchange=e=>change(d=>{d.seed=e.target.valueAsNumber;});
$("jitter").oninput=e=>text("noise","±"+e.target.value+" mm");
$("jitter").onchange=e=>change(d=>{d.jitter_mm=e.target.valueAsNumber;});
$("size").oninput=e=>{
  $("sizeNumber").value=e.target.value;
  text("side",e.target.value+" mm");
  draw(e.target.valueAsNumber);
};
$("size").onchange=$("sizeNumber").onchange=e=>change(d=>{d.sizes_mm[selected]=e.target.valueAsNumber;});
$("target").onclick=()=>isScene(draft)?setStepObject(selected):change(d=>{d.target=d.colors[selected];});
["x","y"].forEach((key,i)=>{
  $(key).onchange=e=>change(d=>{d.positions_mm[selected][i]=e.target.valueAsNumber;});
});
for(const id of ["seed","x","y","sizeNumber"]){
  $(id).onkeydown=e=>{
    if(e.key==="Enter")e.target.blur();
    if(e.key==="Escape"){renderEditor();e.target.blur();}
  };
}
$("undo").onclick=()=>restoreEdit(undo,redo);
$("redo").onclick=()=>restoreEdit(redo,undo);
$("reset").onclick=()=>isScene(draft)?stepChange(d=>Object.assign(d,copy(original)),0):change(d=>{
  delete d.operation;
  Object.assign(d,copy(original));
},original.colors.indexOf(original.target));
$("layout").onclick=()=>selectView(true);
$("camera").onclick=()=>movie?switchView(true):run(false);
$("run").onclick=()=>run(true);
$("recording").onclick=()=>run(true,true);
for(const stream of ["desk","wrist","both"]){
  $(stream).onclick=()=>{if(movie?.wrist)selectCamera(stream);};
}
$("render").onclick=()=>run(false);
$("playPause").onclick=playback;
$("time").oninput=e=>jump(Number(e.target.value)*movie.control_hz/movie.fps);
$("firstFrame").onclick=()=>jump(0);
$("lastFrame").onclick=()=>jump(movie.actions);
$("prevFrame").onclick=()=>stepImage(-1);
$("nextFrame").onclick=()=>stepImage(1);
$("commandToggle").onclick=()=>toggleCommands($("commandChanges").hidden);
$("speed").onchange=()=>{if(timer!==null){stop();playback();}};
document.addEventListener("keydown",e=>{
  if(!movie?.actions||$("photo").hidden||e.ctrlKey||e.metaKey||e.altKey||e.isComposing||
    e.target.closest("input:not(#time), select, textarea, dialog, [contenteditable]"))return;
  if(e.key==="ArrowLeft")stepImage(-1);
  else if(e.key==="ArrowRight")stepImage(1);
  else if(e.key==="Home")jump(0);
  else if(e.key==="End")jump(movie.actions);
  else if(e.key===" "&&!e.target.closest("button,a")){if(!e.repeat)playback();}
  else return;
  e.preventDefault();
});
$("help").onclick=()=>$("guide").showModal();
$("dismiss").onclick=()=>$("guide").close();
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
document.addEventListener("keydown",e=>{
  if(!editing||e.altKey||e.isComposing||e.target.closest("select, textarea, dialog, [contenteditable], [data-goal]"))return;
  if(drag){
    if(e.key==="Escape"){e.preventDefault();endDrag({type:"pointercancel",pointerId:drag.pointer});}
    return;
  }
  const key=e.key.toLowerCase();
  if(e.ctrlKey||e.metaKey){
    if((key!=="z"&&key!=="y")||e.target.matches("input[type=number]"))return;
    e.preventDefault();
    $(key==="y"||e.shiftKey?"redo":"undo").click();
    return;
  }
  if(e.target.matches("input")||!$("photo").hidden)return;
  const cube=e.target.closest("[data-block]"),step=e.shiftKey?10:1;
  const aim={arrowup:[0,step],arrowdown:[0,-step],arrowleft:[-step,0],arrowright:[step,0]}[key];
  if(!aim&&key!=="delete"&&!(cube&&(key==="enter"||key===" ")))return;
  e.preventDefault();
  if(cube)selected=Number(cube.dataset.block);
  if(aim)change(d=>{d.positions_mm[selected]=d.positions_mm[selected].map((v,i)=>Number((v+aim[i]).toFixed(3)));});
  else if(key==="delete"){if(!e.repeat&&draft.colors.length>1)remove();}
  else{renderEditor();draw();}
  focusCube();
});
show("generator",live);show("render",live);
function updateMode(){text("mode",live?L("Local simulation","本地仿真"):canPlay?L("Local data","本地示教"):L("Offline","离线编辑"));}
updateMode();
$("mode").className=live||canPlay?"online":"";
__PROP_JS__
extension.install?.();
buildMenu();
choose(spec,split,index);
function taskLink(){return /^#(?:tasks?|setup)=/.test(location.hash);}
function followLink(){
  if(!taskLink())return;
  try{
    ensure(location.hash.length<=4096,L("Link is too long.","链接过长。"));
    const group=location.hash.startsWith("#tasks=");
    const setup=location.hash.startsWith("#setup=");
    const data=JSON.parse(decodeURIComponent(location.hash.slice(location.hash.indexOf("=")+1)));
    const allowed=ref=>["registered","demonstration"].includes(ref?.kind)||extension.acceptsLink?.(ref);
    ensure(group?data?.kind==="task_set"&&Array.isArray(data.tasks)&&data.tasks.every(allowed):allowed(data),
      L("Choose a registered task or training demo.","链接须指定正式任务或训练示教。"));
    if(group){
      if(importSet(data))msg(L("Task list → Make editable to edit this set.","打开任务清单，选择「转为可编辑副本」即可编辑整组任务。"));
    }else{
      importConfig(data);
      if(setup)$("props").click();
    }
  }catch(e){msg(L("Invalid task link. Check the version and episode ID.","任务链接无效，请核对版本和回合 ID。"),true);}
}
if(taskLink())followLink();
else if(location.hash==="#compare")$("compare").click();
else if(location.hash!=="#library"){$("edit").click();starter=editorEntry;}
window.addEventListener("hashchange",followLink);
})();
