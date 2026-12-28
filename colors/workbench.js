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
  "切换任务导航": "Toggle navigation",
  "任务导航": "Task navigator",
  "工作区": "Workspace",
  "任务库": "Task library",
  "方块编辑器": "Cube editor",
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
  "重置": "Reset",
  "数据划分": "Dataset split",
  "自定义场景": "Custom scene",
  "编辑副本": "Edit a copy",
  "训练示教": "Demo",
  "选择训练示教": "Select a training demonstration",
  "复制取数命令": "Copy fetch command",
  "任务指令": "Instruction",
  "俯视布局": "Top view",
  "仿真画面": "Simulation",
  "显示网格": "Show grid",
  "显示物体名称": "Show labels",
  "专注场景": "Focus scene",
  "专注场景  F": "Focus scene  F",
  "桌面俯视图，横轴向右，纵轴向后，单位毫米": "Top view in millimeters. X points right and Y points toward the back.",
  "示教相机": "Demo camera",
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
  "设为抓取目标": "Set as target",
  "任务只按颜色指代，目标颜色必须唯一。选中方块后也可用方向键微调。": "The target color must be unique. Select a cube and use the arrow keys to adjust its position.",
  "播放本地示教　▶": "Play recording  ▶",
  "运行脚本专家": "Run expert",
  "使用 COLORS Studio": "Using COLORS Studio",
  "关闭": "Close",
  "任务库使用冻结的初态和指令。任务 ID 和示教 ID 均从 0 开始，与命令行和 Python 一致。先选择分区，再输入任务 ID。换色和换位时保持方块坐标不变。": "Task IDs and demo IDs start at zero, just as in the CLI and Python API. Choose a split before entering a task ID. Changing the target or swapping colors keeps the cube positions fixed.",
  "训练分区可逐条选示教，查看对应的初态与指令。先复制取数命令，在启动 Studio 的目录中执行。本机版直接读取校验过的 HDF5，可切换桌面和腕部相机，按每秒 4 帧预览。原始动作和图像保留每秒 20 步。": "The training split lists recorded demonstrations. Run the copied fetch command from the directory where you start Studio. The local viewer reads verified HDF5 files and previews both cameras at 4 fps. Original images and actions are recorded at 20 Hz.",
  "在方块编辑器中调整数量、颜色、尺寸和位置。导出的 JSON 可导回 Studio，也可在 Python 中使用。": "Change the number, color, size and position of cubes in the editor. Export a JSON file to load it in Studio or Python.",
  "离线版支持浏览、编辑和导出。只需读取示教时可安装 data 依赖。仿真、脚本回放和原子生成器需要 sim 依赖。在源码目录运行以下命令。Windows 上可用 setup.ps1 安装。": "You can browse, edit and export offline. Install the data extra to replay demonstrations, or the sim extra for simulation, action replay and the generator. Run these commands in the project directory. On Windows you can also use setup.ps1.",
  "在俯视图中调整物体布局，切换到仿真画面查看相机视角。运行脚本专家后，可按事件回放抓取和放置过程。专家根据仿真器提供的物体位置与身份控制机械臂。": "Arrange objects in Top view and switch to Simulation for the camera view. Run the scripted expert to replay grasps and placements by event. The expert uses object positions and identities from the simulator.",
  "复制代码或命令": "Copy code or command",
  "关闭代码": "Close code"
};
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
  editing?renderEditor():renderCatalog();
  draw();
  controls();
  transitionTask();
  updateMode();
  if(!work)msg();
  if(movie){
    verdict(movie.verdict);
    if(!$("photo").hidden){switchView(true);seek(+$("time").value)}
  }
  text("playPause",timer===null?L("Play","播放"):L("Pause","暂停"));
};

const prefersStill=matchMedia('(prefers-reduced-motion: reduce)');
const glyphs={
 leftPanel:'M3 4h18v16H3zM9 4v16',rightPanel:'M3 4h18v16H3zM15 4v16',
 back:'M15 5l-7 7 7 7',next:'M9 5l7 7-7 7',copyTask:'M15 6l3 3m-14 11 4-1L21 6l-3-3L5 16z',
 library:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 edit:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10',
 load:'M4 14v5h16v-5M12 15V3m-5 5 5-5 5 5',save:'M4 14v5h16v-5M12 3v12m-5-5 5 5 5-5',
 gridToggle:'M4 4h16v16H4zM4 12h16M12 4v16',
 namesToggle:'M4 8V5h16v3m-8-3v14m-4 0h8',
 focusMode:'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 2.8q-1 .4-1 2.2m0 3h.01',
 copyCode:'M9 9h11v12H9zM6 16H4V3h11v3'
};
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
 if(e.repeat||e.ctrlKey||e.altKey||e.metaKey||e.target.closest('input, select, textarea, dialog, [contenteditable]'))return;
 if(e.key.toLowerCase()==='f'||(e.key==='Escape'&&document.body.classList.contains('zen')))focusStage();
});
for(const side of ['left','right']){
 const b=$(side+'Panel');
 b.onclick=()=>{if(document.body.classList.contains('zen'))focusStage();document.body.classList.toggle('no-'+side,!flag(b,'aria-expanded'))};
}
function modelShape(type,size,color){
 const w=size/2;
 if(type==='sphere')return `<circle r="${w}" fill="${color}"/><circle r="${w}" fill="url(#sphere)"/>`;
 if(type==='cylinder')return `<rect x="${-w}" y="${-w}" width="${size}" height="${size+8}" rx="${w}" fill="${color}"/><rect x="${-w}" y="${-w}" width="${size}" height="${size+8}" rx="${w}" fill="url(#wall)"/><circle r="${w}" fill="${color}"/><circle r="${w}" fill="url(#sheen)" stroke="#fff" stroke-opacity=".55"/>`;
 const h=type==='cuboid'?32:type==='triangular_prism'?28:w;
 const face=(shift,fill,other='')=>`<rect x="${-w}" y="${-h+shift}" width="${size}" height="${h*2}" rx="3" fill="${fill}" ${other}/>`;
 return face(6,color)+face(6,'#0e121c','opacity=".32"')+face(0,color)+face(0,'url(#sheen)','stroke="white" stroke-width="1" stroke-opacity=".54"')+
 (type==='triangular_prism'?`<path d="M0 -28v56h${-w}v-56Z" fill="white" opacity=".3"/>`:'');
}
let previous=null;
function transitionTask(){
 $('language').classList.toggle('long',$('language').textContent.length>74);
 const now={task:editing?'edit':spec.name+split+index+'/'+demo,language:$('language').textContent,variant};
 document.body.classList.toggle('editing',editing);
 const diff=previous&&previous.task!==now.task;
 if(previous&&!prefersStill.matches){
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
  swatch.style.background=spec.name==="CUBES-COLORS"?hues[o.color][1]:"rgb("+o.rgb.join(",")+")";
  el.append(swatch,name,xy);
  tree.append(el);
 }
}

 previous=now;
}
$('board').addEventListener('pointerdown',e=>{if(e.target.closest('[data-block]'))$('board').classList.add('holding')});
for(const kind of ['pointerup','pointercancel','lostpointercapture'])$('board').addEventListener(kind,()=>$('board').classList.remove('holding'));

const settings = JSON.parse($("settings").textContent);
const suites = JSON.parse($("data").textContent);
const live = !!settings.token&&settings.physics;
const canPlay = !!settings.token&&settings.recordings;
let hues,details,labels,shapes;
function updateLabels(){
hues = {
  red:[L("Red","红"),"#d75446"], green:[L("Green","绿"),"#29915c"], blue:[L("Blue","蓝"),"#396ed2"],
  orange:[L("Orange","橙"),"#eb883b"], yellow:[L("Yellow","黄"),"#e7bc37"], purple:[L("Purple","紫"),"#8e58c4"]
};
details = {
  "CUBES-COLORS":{
    desc:L("Select and grasp","选色与抓取"),
    question:L("Keep the initial scene fixed and request each of the three colors. The swap control exchanges two colors while keeping the instruction unchanged.","相同初态，分别指定三个颜色。换位对照保留指令，只交换目标与干扰块的颜色。"),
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
let spec=suites[0], split="test", index=0, variant="", editing=false, demo=null, wrist=false;
let draft=null, original=null, selected=0, undo=[], drag=null;
let generation=0, work=null, movie=null, timer=null;
const current = () => spec.sections[split][index];
const isDemo = () => !editing && demo!==null;
const detail = () => isDemo()?current().demos[demo]:current().variants[variant];
const objects = () => editing ? draft.positions_mm.map((xy,i)=>({
  id:"cube"+i,color:draft.colors[i],shape:"cube",xy,size:draft.sizes_mm[i]
})) : (detail().objects || current().objects);
const config = () => editing ? copy(draft) : isDemo() ? {
  version:settings.version,kind:"demonstration",suite:spec.name,
  task_id:index,demo_id:demo,episode_id:detail().episode_id
} : {
  version:settings.version,kind:"registered",suite:spec.name,split,
  task_id:index,variant,episode_id:detail().episode_id
};
function buildMenu(){
  $("benchmarks").replaceChildren(); $("diagnostics").replaceChildren();
  for (const s of suites){
    const {title=s.title,desc,path}=details[s.name];
    const el=button("",()=>choose(s,s.splits.test?"test":"diagnostic",0),false,"entry");
    el.dataset.suite=s.name;el.title=desc;
    el.innerHTML='<svg viewBox="0 0 25 26" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+path+'"/></svg><span><strong></strong><small></small></span>';
    el.querySelector('strong').textContent=title;
    el.querySelector('small').textContent=desc;
    $(s.category==="benchmark"?"benchmarks":"diagnostics").append(el);
  }
}
function choose(s,group,id,key=null,example=null){
  spec=s; split=group; index=id; editing=false;
  demo=group==="train"&&key===null?(example??0):null;
  variant=key||current().variant;
  paint();
}
function renderDifficulty(profile, diagnostic){
  const badge=$("track"), axes=$("axes");
  axes.replaceChildren();
  axes.hidden=!profile;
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
  const row=current(), definition=details[spec.name], n=spec.splits[split];
  const cube=spec.name==="CUBES-COLORS";
  text("eyebrow",spec.category==="benchmark"?L("Benchmarks","评测套件"):L("Diagnostics","独立诊断"));
  text("title",definition.title||spec.title);
  $("number").max=n-1; $("number").value=index; text("total",L("/ "+(n-1),"共 "+n+" 题"));
  $("back").disabled=index===0; $("next").disabled=index===n-1;
  $("splits").replaceChildren();
  for(const key of ["train","val","id","test","diagnostic"].filter(k=>Object.hasOwn(spec.splits,k))){
    let name=key==="test"&&spec.splits.id?L("Held out","留出"):labels[key];
    $("splits").append(button(name+" "+spec.splits[key],()=>choose(spec,key,0),key===split));
  }
  show("copyTask",cube);
  show("demoTools",!!row.demos);
  if(row.demos){
    const list=$("demoSelect");
    list.replaceChildren(new Option(L("Task definition","任务定义"),""));
    row.demos.forEach((d,i)=>{
      const target=d.target?" · "+hues[d.target][0]+L("","色"):"";
      list.add(new Option("ID "+i+target,i));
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
  text("language",detail().language);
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
function validate(d){
  const expected="colors jitter_mm kind positions_mm seed sizes_mm target version";
  ensure(d&&d.kind==="cubes"&&d.version===settings.version&&Object.keys(d).sort().join(" ")===expected,L("Incomplete or incompatible cube configuration.","方块配置字段不完整或版本不符。"));
  const a=d.colors,n=a.length,j=d.jitter_mm;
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
      ensure(Math.hypot(x-p[0],y-p[1])>=85+2*Math.SQRT2*j,
        L("Not enough gripper clearance. Minimum anchor distance at this jitter is ","夹爪空间不足。当前扰动下，两个锚点至少相距 ")+Math.ceil(85+2*Math.SQRT2*j)+" mm。");
    }
  }
}
function begin(d){
  validate(d);
  draft=copy(d); original=copy(d); selected=d.colors.indexOf(d.target);
  undo=[]; editing=true; paint();
}
function copyTask(){
  const row=current(), d=copy(row.draft);
  if(isDemo()){d.seed=detail().seed;d.target=detail().target;}
  else if(variant==="swap"){
    const k=d.colors.indexOf(d.target), other=(k+1)%3;
    [d.colors[k],d.colors[other]]=[d.colors[other],d.colors[k]];
  }else d.target=variant;
  begin(d);
}
function remember(previous,slot){
  undo.push({draft:copy(previous),selected:slot});
  if(undo.length>60)undo.shift();
}
function change(edit,newSlot=selected){
  const next=copy(draft);
  try{edit(next);validate(next);}
  catch(e){renderEditor();draw();msg(e.message,true);return;}
  if(JSON.stringify(next)===JSON.stringify(draft)){renderEditor();return;}
  remember(draft,selected);draft=next;selected=newSlot;paint();
}
function align(d){
  const n=d.colors.length, pitch=Math.min(150,Math.floor((500-2*d.jitter_mm)/Math.max(1,n-1)));
  d.positions_mm=d.colors.map((_,i)=>[Math.round((i-(n-1)/2)*pitch),60]);
}
function add(){
  change(d=>{
    ensure(d.colors.length<5,L("You can add up to five cubes.","最多放置五个方块。"));
    d.colors.push(Object.keys(hues).find(c=>!d.colors.includes(c)));
    d.sizes_mm.push(40);
    const j=d.jitter_mm;
    for(const y of [60,160-j,j]){
      for(let x=-250+j;x<=250-j;x+=2){
        if(d.positions_mm.every(p=>Math.hypot(x-p[0],y-p[1])>=85+2*Math.SQRT2*j)){
          d.positions_mm.push([x,y]);return;
        }
      }
    }
    align(d);
  },draft.colors.length);
}
function remove(){
  change(d=>{
    ensure(d.colors.length>1,L("Keep at least one cube in the scene.","场景至少保留一个方块。"));
    for(const a of [d.colors,d.sizes_mm,d.positions_mm])a.splice(selected,1);
    if(!d.colors.includes(d.target)) d.target=d.colors.find(c=>d.colors.filter(v=>v===c).length===1);
  },Math.min(selected,draft.colors.length-2));
}
function setHue(color){
  change(d=>{
    const old=d.colors[selected],idx=d.colors.indexOf(color);
    if(old===color)return;
    if(idx!==-1&&(old===d.target||color===d.target))d.colors[idx]=old;
    d.colors[selected]=color;
    if(old===d.target)d.target=color;
  });
}
function renderEditor(){
  const n=draft.colors.length, active=draft.colors[selected];
  text("eyebrow",L("Custom","自定义")); text("title",L("Cube editor","方块编辑器"));
  text("count",n+" / 5");
  $("objectList").replaceChildren();
  draft.colors.forEach((c,i)=>{
    const el=button("",()=>{selected=i;renderEditor();draw();},i===selected,"entry");
    el.dataset.object=i;
    const summary=document.createElement("span");
    summary.innerHTML="<strong>"+(i+1)+" · "+hues[c][0]+L("","色")+(c===draft.target?L(" · Target","　目标"):"")+"</strong><small>"+draft.sizes_mm[i]+" mm　("+draft.positions_mm[i].join(", ")+")</small>";
    el.append(dot(c),summary);$("objectList").append(el);
  });
  $("add").disabled=n===5; $("remove").disabled=n===1;
  $("shuffle").disabled=n===1; $("undo").disabled=!undo.length;
  $("seed").value=draft.seed; $("jitter").value=draft.jitter_mm;
  text("noise","±"+draft.jitter_mm+" mm");
  text("objectName",pad(selected+1)+" · "+hues[active][0]+L(" cube","色方块"));
  $("colors").replaceChildren();
  for(const key of Object.keys(hues)){
    const el=button(hues[key][0],()=>setHue(key),key===active);
    el.dataset.hue=key; el.prepend(dot(key)); $("colors").append(el);
  }
  $("size").value=draft.sizes_mm[selected];text("side",draft.sizes_mm[selected]+" mm");
  $("x").value=draft.positions_mm[selected][0]; $("y").value=draft.positions_mm[selected][1];
  pressed($("target"),active===draft.target);text("target",active===draft.target?L("✓ Current target","✓ 当前抓取目标"):L("Set as target","设为抓取目标"));
  text("language","Pick up the "+draft.target+" cube and hold it.");
  text("queryKind",L("Custom · Pick and hold","自定义 · 抓起并保持")); $("variants").replaceChildren();
}

function draw(){
  const cube=editing||spec.name==="CUBES-COLORS";
  const pads=["colors_length","colors_order_language"].includes(spec.name)&&!editing;
const tray=(x,y)=>`<g transform="translate(${x} ${y})" class="fixture">
    <g filter="url(#cast)"><rect x="-68" y="-54" width="136" height="116" rx="9" fill="var(--edge)"/>
    <rect x="-68" y="-58" width="136" height="116" rx="9" fill="url(#lip)" stroke="var(--edge)"/>
    <rect x="-66.5" y="-56.5" width="133" height="113" rx="8" fill="none" stroke="#fff" stroke-opacity=".6"/>
    <rect x="-60" y="-50" width="120" height="100" rx="4" fill="url(#inset)" stroke="var(--edge)"/>
    <path d="M-59 -45v91h116" stroke="#fff" stroke-opacity=".4" fill="none"/></g>
    <text y="5">${L("Tray","框")}</text></g>`;
  const pad=(x,y,label)=>`<g transform="translate(${x} ${y})" class="fixture"><g filter="url(#cast)">
    <rect x="-45" y="-37" width="90" height="90" rx="6" fill="var(--side)"/>
    <rect x="-45" y="-46" width="90" height="90" rx="6" fill="url(#lip)" stroke="var(--edge)"/>
    <rect x="-44" y="-45" width="88" height="88" rx="5" fill="none" stroke="#fff" stroke-opacity=".52"/>
    <path d="M-34 -26v-9h9m50 0h9v9m0 50v9h-9m-50 0h-9v-9" fill="none" stroke="var(--tick)"/></g><text y="4">${label}</text></g>`;

  let fixtures="";
  if(cube){
    fixtures=tray(175,315)+pad(485,315,L("Platform","平台"));
    if(editing){
      const j=draft.jitter_mm;
      fixtures+='<rect x="'+(80+j)+'" y="'+(50+j)+'" width="'+(500-2*j)+'" height="'+(160-2*j)+'" rx="8" stroke="#73a894" stroke-dasharray="5 5" fill="#d8eee23d"/>';
      fixtures+='<text class="axis" x="330" y="39">Y ↑</text><text class="axis" x="600" y="216">X →</text>';
      for(const p of [-200,-100,0,100,200])fixtures+='<text class="axis" x="'+(330+p)+'" y="232">'+p+'</text>';
    }
  }else if(pads){
    [150,270,390,510].forEach((x,i)=>{fixtures+=pad(x,124,String.fromCharCode(65+i));});
  }else{
    fixtures=tray(548,133)+pad(116,133,L("Platform","平台"))+'<circle cx="330" cy="145" r="89" fill="none" stroke="#adbbb7" stroke-dasharray="3 7"/><circle cx="330" cy="145" r="12" fill="#aebbb6" stroke="#779287"/><text x="330" y="181">'+L('Center','中心标记')+'</text>';
  }
  $("fixtures").innerHTML=fixtures;
  $("blocks").innerHTML=objects().map((o,i)=>{
    const x=o.xy[0]+330,y=210-o.xy[1],size=o.size,half=size/2;
    const rgb=cube?hues[o.color][1]:"rgb("+o.rgb.join(",")+")";
    const z=editing&&selected===i;
    const shape=modelShape(o.shape,size,rgb);
    const c=hues[o.color]?.[0]||L("Gray","灰");
    const label=editing?pad(i+1)+"  "+c:(cube?c+L("","色"):shapes[o.shape]);
    const controls=editing?' class="anchor" role="button" aria-label="'+L('Cube ','方块 ')+(i+1)+L(', ','，')+c+L('','色')+'" tabindex="0" data-block="'+i+'"':"";
    let box='';
    if(z)box='<rect x="'+(-half-7)+'" y="'+(-half-7)+'" width="'+(size+14)+'" height="'+(size+16)+'" rx="6" fill="none" stroke="var(--selection)" stroke-width="1.5"/>';
    return '<g transform="translate('+x+' '+y+')"'+controls+'><rect x="-32" y="-32" width="64" height="68" fill="transparent"/>'+box+'<g filter="url(#shadow)">'+shape+'</g><text class="label" y="'+(editing&&o.xy[1]<44?-half-15:(cube?half+29:49))+'">'+label+'</text></g>';
  }).join("");
  text("viewNote",editing?L("Anchors · mm","锚点 · mm"):L("Fixed start","固定初态"));
  if(editing)text("legend",L("Anchors allow for ±","锚点范围已预留 ±")+draft.jitter_mm+L(" mm of jitter"," mm 扰动"));
  else text("legend",cube?L("Pick up and hold. No placement required.","仅需抓起并保持，无需放置。"):L("Top view is schematic. Use the rendered view to check appearance.","布局示意图，实际物体外观以渲染为准。"));
}
function cursor(event){
  const point=new DOMPoint(event.clientX,event.clientY).matrixTransform($("board").getScreenCTM().inverse());
  return [point.x-330,210-point.y];
}
$("board").addEventListener("pointerdown",e=>{
  const block=e.target.closest("[data-block]");
  if(!editing||!block||e.button!==0||drag)return;
  e.preventDefault();
  const i=Number(block.dataset.block), [x,y]=cursor(e), [a,b]=draft.positions_mm[i];
  drag={start:copy(draft),index:i,pointer:e.pointerId,dx:x-a,dy:y-b,previous:selected};
  selected=i;$("board").setPointerCapture(e.pointerId); renderEditor(); draw();
});
$("board").addEventListener("pointermove",e=>{
  if(!drag||drag.pointer!==e.pointerId)return;
  const [x,y]=cursor(e), d=copy(draft), j=d.jitter_mm;
  d.positions_mm[drag.index]=[
    Math.min(250-j,Math.max(j-250,Math.round(x-drag.dx))),
    Math.min(160-j,Math.max(j,Math.round(y-drag.dy)))];
  try{validate(d);}catch(err){msg(err.message,true);return;}
  draft=d;msg();draw();
  $("x").value=d.positions_mm[selected][0];$("y").value=d.positions_mm[selected][1];
});
function endDrag(e){
  if(!drag||drag.pointer!==e.pointerId)return;
  const last=drag;drag=null;
  if($("board").hasPointerCapture(e.pointerId))$("board").releasePointerCapture(e.pointerId);
  if(e.type==="pointercancel")draft=last.start;
  else if(JSON.stringify(draft)!==JSON.stringify(last.start))remember(last.start,last.previous);
  paint();
}
for(const e of ["pointercancel","pointerup","lostpointercapture"])$("board").addEventListener(e,endDrag);
$("board").addEventListener("keydown",e=>{
  const el=e.target.closest("[data-block]");
  if(!editing||!el)return;
  const key=e.key,step=e.shiftKey?10:1;
  const aim={ArrowUp:[0,step],ArrowDown:[0,-step],ArrowLeft:[-step,0],ArrowRight:[step,0]}[key];
  if(!aim&&key!=="Enter"&&key!==" ")return;
  e.preventDefault();selected=Number(el.dataset.block);
  if(aim)change(d=>{d.positions_mm[selected]=d.positions_mm[selected].map((v,i)=>v+aim[i]);});
  else{renderEditor();draw();}
  document.querySelector('[data-block="'+selected+'"]').focus({preventScroll:true});
});
function stop(){
  if(timer!==null)clearInterval(timer);
  timer=null; text("playPause",L("Play","播放"));
}
function switchView(camera){
  if(!camera)stop();
  show("photo",camera); show("table",!camera);
  pressed($("layout"),!camera);pressed($("camera"),camera);
  if(camera){
    text("viewNote",movie.wrist?L("4 fps · Recording","4 fps · 示教实录"):movie.actions?L("4 fps · Simulation","4 fps · 仿真回放"):L("MuJoCo · Initial state","MuJoCo · 初态"));
    text("legend",movie.actions?movie.actions+L(" controls · 20 Hz"," 个控制步 · 20 Hz"):L("Seed and jitter applied","已应用种子与位置扰动"));
  }else draw();
}
function paint(){
  generation++; stop();movie=null; work=null;drag=null;msg();
  $("frame").removeAttribute("src");show("verdict",false);show("timeline",false);
  const entries=["suites","protocol","picker"];
  entries.forEach(id=>show(id,!editing));
  ["sceneTools","objectEditor","editHistory","editMode"].forEach(id=>show(id,editing));
  show("splits",!editing); show("copyTask",false);show("demoTools",false);show("streams",false);
  pressed($("edit"),editing);pressed($("library"),!editing);
  editing?renderEditor():renderCatalog();
  switchView(false);controls();
  transitionTask();
}
function controls(){
  text("camera",movie?.wrist?L("Recording","示教画面"):L("Simulation","仿真画面"));
  $("camera").disabled=!movie&&!live;
  $("render").disabled=!live||!!work;
  $("run").disabled=!!work;
  show("recording",canPlay&&isDemo());
  $("recording").disabled=!!work;
  text("run",work?L("Running…","正在运行…"):(live?L("Run expert  ▶","运行脚本专家　▶"):L("Simulation setup","本机仿真指南")));
  text("runHint",isDemo()?(canPlay?(live?L("Switch between both recorded cameras. Running the expert starts a separate simulation.","实录读取已下载的 HDF5，可切换相机。脚本专家会重新执行仿真。"):L("Play a local HDF5 recording without simulation. Install the sim extra to run the expert.","实录读取本地 HDF5，无需仿真器。安装 sim 依赖可运行脚本专家。")):L("This is the recorded start and instruction. Open local Studio to play a downloaded demo.","显示记录的初态和指令。用本机版打开已下载的双相机示教。")):
    live?L("Run once from this start. The trajectory and final state are checked separately.","从当前初态执行一次，单独检查操作过程和终态。"):L("Edit and export offline. Robot simulation requires a local installation.","离线版支持编辑与导出。运行机械臂需要本地仿真环境。"));
}
function seek(i){
  if(!movie)return;
  const pos=Math.min(movie.frames.length-1,Math.max(0,i));
  $("time").value=pos; $("frame").src=(wrist?movie.wrist:movie.frames)[pos];
  if(movie.wrist){
    pressed($("desk"),!wrist);pressed($("wrist"),wrist);
    const value=movie.gripper[pos];
    text("action",value===undefined?L("Terminal frame · no action","末帧 · 无动作"):L("Step ","步 ")+(pos*movie.control_hz/movie.fps)+L(" · Gripper "," · 夹爪 ")+value.toFixed(2));
  }
  text("stamp",(pos/movie.fps).toFixed(2)+" / "+(movie.actions/movie.control_hz).toFixed(1)+" s");
}
function playback(){
  if(!movie||!movie.actions)return;
  if(timer!==null){stop();return;}
  if(Number($("time").value)===movie.frames.length-1)seek(0);
  text("playPause",L("Pause","暂停"));
  timer=setInterval(()=>{
    const i=Number($("time").value)+1;seek(i);
    if(i>=movie.frames.length-1)stop();
  },1000/movie.fps);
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
      stop();switchView(true);seek(Math.round(event.t*movie.fps));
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
    movie=result;wrist=false;msg(); $("time").max=movie.frames.length-1;
    show("streams",!!movie.wrist);$("photo").classList.toggle("hasRecording",!!movie.wrist);
    show("timeline",!!movie.actions);seek(0);switchView(true);verdict(movie.verdict);
    if(play)playback();
  }catch(e){ if(stamp===generation)msg((recording?L("Cannot read the recording.","无法读取实录。"):L("Simulation did not finish.","无法完成仿真。"))+e.message,true); }
  finally{if(work===stamp){work=null;controls();}}
}

function importConfig(data){
  if(data?.kind==="cubes"){begin(data);return;}
  if(data?.kind==="demonstration"){
    const s=suites.find(x=>x.name===data.suite);
    const d=s?.sections.train?.[data.task_id]?.demos?.[data.demo_id];
    ensure(data.version===settings.version&&Object.keys(data).sort().join(" ")==="demo_id episode_id kind suite task_id version"&&
      Number.isInteger(data.task_id)&&Number.isInteger(data.demo_id)&&d&&typeof data.episode_id==="string"&&d.episode_id===data.episode_id,
      L("Demo reference does not match the training catalog.","示教引用与当前训练清单不符。"));
    choose(s,"train",data.task_id,null,data.demo_id);return;
  }
  ensure(data&&data.kind==="registered"&&data.version===settings.version&&
    Object.keys(data).sort().join(" ")==="episode_id kind split suite task_id variant version",L("Choose one task JSON exported by Studio.","请选择 Studio 导出的单题 JSON。"));
  const s=suites.find(x=>x.name===data.suite);
  ensure(s&&typeof data.split==="string"&&Object.hasOwn(s.sections,data.split)&&Number.isInteger(data.task_id),L("Unknown suite, split or task ID.","套件、划分或题号不存在。"));
  const t=s.sections[data.split][data.task_id];
  ensure(t&&typeof data.variant==="string"&&Object.hasOwn(t.variants,data.variant)&&
    t.variants[data.variant].episode_id===data.episode_id,L("Configuration does not match this task version.","配置与当前版本的任务摘要不符。"));
  choose(s,data.split,data.task_id,data.variant);
}
$("load").onclick=()=>$("upload").click();
$("upload").onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
    ensure(file.size<=4096,L("Configuration exceeds 4 KiB.","配置大小不能超过 4 KiB。"));
    importConfig(JSON.parse(await file.text()));msg(L("Imported ","已导入 ")+file.name);
  }catch(err){msg(L("Import failed.","导入失败。")+err.message,true);}
  finally{e.target.value="";}
};
$("save").onclick=()=>{
  const blob=new Blob([JSON.stringify(config(),null,2)+"\n"],{type:"application/json"});
  const url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download="task.json";document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
};
async function copyText(code,hint){
  try{await navigator.clipboard.writeText(code);msg(hint);}
  catch{ text("code",code);$("codeDialog").showModal(); }
}
$("copyCode").onclick=()=>{
  const code=isDemo()?"import colors\n\nsuite = colors.load("+JSON.stringify(spec.name)+", split=\"train\")\n"+
    "task = suite.get_demo_task("+index+", "+demo+")\nprint(task.language)\n"+
    "sample = suite.get_demo("+index+", "+demo+", wrist=True)\nprint(sample[\"actions\"].shape)":
    "import colors\n\ntask = colors.load_task("+JSON.stringify(config(),null,4)+")\nwith colors.make(task) as env:\n    obs, info = env.reset()\n    print(obs[\"language\"])";
  copyText(code,L("Python code copied.","已复制 Python 代码。"));
};
$("fetchCode").onclick=()=>copyText("colors-bench fetch --suite "+spec.name+" --task-id "+index,L("Fetch command copied. Run it from the Studio working directory.","已复制取数命令。请在启动 Studio 的目录里运行。"));
$("demoSelect").onchange=e=>{demo=e.target.value===""?null:Number(e.target.value);paint();};
$("closeCode").onclick=()=>$("codeDialog").close();
$("library").onclick=()=>{if(editing){editing=false;paint();}};
$("edit").onclick=()=>{
  if(editing)return;
  if(draft){editing=true;paint();}
  else if(spec.name==="CUBES-COLORS")copyTask();
  else begin(suites[0].sections.test[0].draft);
};
$("copyTask").onclick=()=>{
  if(draft&&JSON.stringify(original)!==JSON.stringify(draft)&&!window.confirm(L("Replace the unsaved cube scene with this task?","用当前任务替换尚未导出的方块草稿？")))return;
  copyTask();
};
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
$("size").oninput=e=>text("side",e.target.value+" mm");
$("size").onchange=e=>change(d=>{d.sizes_mm[selected]=e.target.valueAsNumber;});
$("target").onclick=()=>change(d=>{d.target=d.colors[selected];});
["x","y"].forEach((key,i)=>{
  $(key).onchange=e=>change(d=>{d.positions_mm[selected][i]=e.target.valueAsNumber;});
});
$("undo").onclick=()=>{
  const past=undo.pop(); if(!past)return;
  draft=past.draft;selected=past.selected;paint();
};
$("reset").onclick=()=>change(d=>Object.assign(d,copy(original)),original?.colors?.indexOf(original.target)??0);
$("layout").onclick=()=>switchView(false);
$("camera").onclick=()=>movie?switchView(true):run(false);
$("run").onclick=()=>run(true);
$("recording").onclick=()=>run(true,true);
for(const stream of ["desk","wrist"]){
  $(stream).onclick=()=>{if(movie?.wrist){wrist=stream==="wrist";seek(Number($("time").value));}};
}
$("render").onclick=()=>run(false);
$("playPause").onclick=playback;
$("time").oninput=e=>{stop();seek(Number(e.target.value));};
$("help").onclick=()=>$("guide").showModal();
$("dismiss").onclick=()=>$("guide").close();
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
document.addEventListener("keydown",e=>{
  if(!editing||e.target.tagName==="INPUT"||document.querySelector("dialog[open]"))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){
    e.preventDefault();$("undo").click();
  }
});
show("generator",live);show("render",live);
function updateMode(){text("mode",live?L("Local simulation","本地仿真"):canPlay?L("Local data","本地示教"):L("Offline","离线编辑"));}
updateMode();
$("mode").className=live||canPlay?"online":"";
buildMenu();
choose(spec,split,index);
function followLink(){
  if(!location.hash.startsWith("#task="))return;
  try{
    ensure(location.hash.length<=4096,L("Link is too long.","链接过长。"));
    const ref=JSON.parse(decodeURIComponent(location.hash.slice(6)));
    ensure(["registered","demonstration"].includes(ref?.kind),L("Choose a registered task or training demo.","链接须指定正式任务或训练示教。"));
    importConfig(ref);
  }catch(e){msg(L("Invalid task link. Check the version and episode ID.","任务链接无效，请核对版本和回合 ID。"),true);}
}
followLink();
window.addEventListener("hashchange",followLink);
})();
