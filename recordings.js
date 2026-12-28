"use strict";
(() => {
  const {hz,suites}=RECORDINGS;
  const $=id=>document.getElementById(id);
  const set=(id,value)=>$(id).textContent=value;
  const pressed=(id,on)=>$(id).setAttribute("aria-pressed",String(on));
  const pad=i=>String(i).padStart(2,"0");
  const primary=$("a"), secondary=$("b"), rail=$("takes");
  const preference="colors.home.locale";
  let chinese=false;
  try{chinese=localStorage.getItem(preference)==="zh-CN";}catch{/* optional */}
  const L=(en,zh)=>chinese?zh:en;
  const labels=Array.from(document.querySelectorAll("[data-zh]"),el=>[el,el.textContent,el.dataset.zh]);
  const accessible=Array.from(document.querySelectorAll("[data-label-zh]"),el=>[el,el.getAttribute("aria-label"),el.dataset.labelZh]);
  const colors={red:"红色",green:"绿色",blue:"蓝色",orange:"橙色",yellow:"黄色",purple:"紫色"};
  const shapes={cube:["cube","方块"],cuboid:["block","长方体"],cylinder:["cylinder","圆柱"],sphere:["sphere","球体"],triangular_prism:["prism","三棱柱"]};
  const goals={front:"前",behind:"后",left:"左",right:"右",front_left:"左前",front_right:"右前",
    back_left:"左后",back_right:"右后",inside:"框内",on:"平台",hold:"保持"};
  let key, current, other=null, camera="desk", step=0, token=0, playing=false, handle=0, jsonURL;
  let control=false;
  const axes=["color","shape","goal"];
  const list=()=>control?CONTROL_SCENE.rows:suites[key].rows;
  const end=row=>row.trace.length-1;
  const seconds=t=>(t/hz).toFixed(2);
  const sameStart=()=>list().filter(r=>r!==current&&r.start===current.start);
  const stopAt=()=>other?Math.min(end(current),end(other)):end(current);
  const separation=i=>{
    const a=current.trace[i],b=other.trace[i];
    return Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]).toFixed(1);
  };
  const nameOf=row=>L(row.color[0].toUpperCase()+row.color.slice(1)+" "+shapes[row.shape][0],colors[row.color]+shapes[row.shape][1]);
  const destinations={on:"Platform",inside:"Tray",hold:"Hold"};
  const route=row=>row.steps.map(([,rel,anchor])=>anchor.startsWith("pad")?anchor.slice(3):
    L(destinations[rel]||rel.replaceAll("_"," "),goals[rel])).join(" → ");
  const short=row=>key==="CUBES-COLORS"?nameOf(row):row.steps[0][2].startsWith("pad")?
    route(row):nameOf(row)+" → "+route(row);
  const brief=row=>L("Task ","任务 ")+pad(row.task)+" · "+short(row);
  const idOf=row=>L("Train ","训练 ")+pad(row.task)+" · "+L("Demo ","示教 ")+row.ref.demo_id;
  const diff=row=>axes.filter(k=>row[k]!==current[k]);
  const vary=axis=>sameStart().find(row=>diff(row).length===1&&row[axis]!==current[axis]);
  function appendPrompt(node,row){
    if(!control||!other||diff(other).length!==1){
      node.append(document.createTextNode(row.language));return;
    }
    const a=current.language.split(" "),b=other.language.split(" "),words=row.language.split(" ");
    let first=0,tail=0;
    while(first<Math.min(a.length,b.length)&&a[first]===b[first])first++;
    while(first+tail<Math.min(a.length,b.length)&&a[a.length-1-tail]===b[b.length-1-tail])tail++;
    const mark=document.createElement("mark");
    if(current.color!==other.color)mark.dataset.hue=row.color;
    mark.textContent=words.slice(first,words.length-tail).join(" ");
    node.append(first?words.slice(0,first).join(" ")+" ":"",mark,tail?" "+words.slice(-tail).join(" "):"");
  }
  const command=v=>v==null?L("Terminal","末态"):v===0?L("Idle","空闲"):v>0?L("Close","闭合"):L("Open","张开");
  function visibleSelection(){
    const selected=rail.querySelector('[aria-pressed="true"]');
    if(!selected)return;
    const r=rail.getBoundingClientRect(),s=selected.getBoundingClientRect();
    if(s.y<r.y||s.bottom>r.bottom)rail.scrollTop+=s.y-r.y-(r.height-s.height)/2;
    if(s.x<r.x||s.right>r.right)rail.scrollLeft+=s.x-r.x-(r.width-s.width)/2;
  }
  function library(){
    const query=$("filter").value.trim().toLowerCase();
    const nodes=[];
    for(const row of list()){
      const match=[pad(row.task),row.language,short(row),colors[row.color]+shapes[row.shape][1],goals[row.goal],route(row).replaceAll(" → ","")].join(" ").toLowerCase();
      if(query&&!match.includes(query))continue;
      const node=document.createElement("button"),label=document.createElement("span"),caption=document.createElement("strong");
      const img=document.createElement("img"),sub=document.createElement("small");
      img.loading="lazy";img.alt="";img.src=row.video.replace(/\.mp4$/,".jpg");
      node.dataset.task=row.task;
      node.title=row.language;
      node.setAttribute("aria-pressed",String(current===row));
      caption.textContent=row.steps[0][2].startsWith("pad")?route(row):nameOf(row);
      sub.textContent=pad(row.task)+" · "+end(row)/hz+" s"+(row.steps[0][2].startsWith("pad")?" · "+nameOf(row):" · "+route(row));
      label.append(caption,sub);
      node.append(img,label);
      node.onclick=()=>{
        if(current===row)return;
        const same=row.start===current.start;
        show(key,row,same?step:0,other===row?current:other);
        rail.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
      };
      nodes.push(node);
    }
    rail.replaceChildren(...nodes);
    $("empty").hidden=!!nodes.length;
    set("count",nodes.length+" / "+list().length);
    visibleSelection();
  }
  function drawTrace(){
    const plot=$("plot");
    plot.replaceChildren();
    const max=stopAt();
    for(const [row,color] of [[current,"#86bdff"],[other,"#ffb574"]]){
      if(!row)continue;
      const path=document.createElementNS("http://www.w3.org/2000/svg","polyline");
      path.setAttribute("points",row.trace.slice(0,max+1).map(([, , ,mm],i)=>1000*i/max+","+(56-mm*.63)).join(" "));
      path.setAttribute("fill","none");
      path.setAttribute("stroke",color);
      path.setAttribute("stroke-width","1.7");
      path.setAttribute("stroke-linejoin","round");
      path.setAttribute("vector-effect","non-scaling-stroke");
      plot.append(path);
    }
    $("scrub").max=max;
    $("changes").replaceChildren();
    const changes=new Map();
    for(const [row,side] of [[current,"A"],[other,"B"]]){
      if(!row)continue;
      for(const i of row.changes){
        if(i>max)continue;
        const label=command(row.trace[i][4]),id=i+"-"+label;
        if(changes.has(id))changes.get(id).side="A+B";
        else changes.set(id,{i,side,label});
      }
    }
    for(const {i,side,label} of [...changes.values()].sort((a,b)=>a.i-b.i)){
      const button=document.createElement("button");
      button.textContent=(other&&side!=="A+B"?side+" · ":"")+label+" "+seconds(i)+" s";
      button.dataset.step=i;
      button.onclick=()=>seek(i);
      $("changes").append(button);
    }
  }
  function frame(time){
    step=Math.max(0,Math.min(Math.round(time)||0,stopAt()));
    $("scrub").value=step;
    $("scrub").setAttribute("aria-valuetext",step+" · "+seconds(step)+" s");
    $("cursor").style.setProperty("--pos",step/stopAt()*100+"%");
    set("stamp",seconds(step)+" / "+seconds(stopAt())+" s");
    set("clock",L("Step ","步 ")+step+" · "+hz+" Hz");
    const value=row=>row.trace[step][3].toFixed(1)+" mm";
    set("opening",other?"A "+value(current):L("Jaw opening ","夹爪开口 ")+value(current));
    if(other){
      const b=document.createElement("b");
      b.textContent="　B "+value(other);$("opening").append(b);
      set("separation",separation(step)+" mm");
    }
    for(const mark of $("changes").children){
      const at=Number(mark.dataset.step)===step;
      if(at)mark.setAttribute("aria-current","true");
      else if(mark.hasAttribute("aria-current"))mark.removeAttribute("aria-current");
    }
    set("command",other?"A "+command(current.trace[step][4])+" · B "+command(other.trace[step][4]):
      L("Command · ","指令 · ")+command(current.trace[step][4]));
    $("back").disabled=step===0;$("next").disabled=step===stopAt();
  }
  function playLabel(){
    const label=playing?L("Pause","暂停"):L("Play","播放");
    $("play").setAttribute("aria-label",label);$("play").title=label;
    $("play-icon").setAttribute("d",playing?"M4 3h4v14H4zm8 0h4v14h-4z":"M5 3 17 10 5 17Z");
  }
  function pause(){
    token++;
    if(handle)cancelAnimationFrame(handle);
    handle=0;playing=false;
    primary.pause();secondary.pause();
    playLabel();
  }
  function position(video){
    // Seek inside the presentation interval. The final image is timestamped N/hz.
    if(video.readyState>0)video.currentTime=(step+.05)/hz;
  }
  function seek(t){
    pause();frame(t);position(primary);
    if(other)position(secondary);
  }
  function tick(){
    if(!playing)return;
    const time=primary.currentTime;
    const t=Math.floor(time*hz+.0001);
    if(t>=stopAt()){seek(stopAt());return;}
    if(other&&Math.abs(secondary.currentTime-time)>.045&&!secondary.seeking)
      secondary.currentTime=time;
    if(t!==step)frame(t);
    handle=requestAnimationFrame(tick);
  }
  async function toggle(){
    if(playing){seek(step);return;}
    if(step===stopAt())seek(0);
    const epoch=++token;
    playing=true;playLabel();
    try{
      await Promise.all((other?[primary,secondary]:[primary]).map(v=>v.play()));
      if(epoch===token)tick();
    }catch{
      if(epoch===token){pause();$("video-error").hidden=false;}
    }
  }
  function attach(video,row){
    video.onloadedmetadata=video.onended=video.onerror=null;
    if(!row){
      if(video.hasAttribute("src")){video.removeAttribute("src");video.removeAttribute("poster");video.load();}
      return;
    }
    video.onloadedmetadata=()=>position(video);
    video.onended=()=>{if(playing)seek(stopAt());};
    video.onerror=()=>{pause();$("video-error").hidden=false;};
    if(video.getAttribute("src")!==row.video||video.error){
      video.poster=row.video.replace(/\.mp4$/,".jpg");
      video.src=row.video;video.preload="auto";video.load();
    }else position(video);
    video.playbackRate=Number($("rate").value);
  }
  function showCamera(){
    $("stage").classList.toggle("paired",!!other);
    $("stage").classList.toggle("hand",camera==="wrist");
    $("secondary").hidden=!other;$("b-label").hidden=!!other;
    const view=camera==="desk"?L("Desk","桌面"):L("Wrist","腕部");
    set("a-label",other?"A · "+pad(current.task)+" · "+view:L("Desk","桌面相机"));
    set("b-label",L("Wrist","腕部相机"));
    if(other)set("other-label","B · "+pad(other.task)+" · "+view);
    pressed("desk",camera==="desk");pressed("wrist",camera==="wrist");
  }
  function present(){
    library();
    const all=Object.values(suites),n=all.reduce((sum,s)=>sum+s.rows.length,0);
    set("totals",control?L("One training scene · 8 prompts · 2 cameras","一个训练场景 · 八条指令 · 双相机"):
      n+L(" recordings · "," 条实录 · ")+all.length+L(" suites · 2 cameras"," 套基准 · 双相机"));
    set("study",control?L("All recordings →","全部示教实录 →"):L("One scene, eight prompts →","一个场景，八条指令 →"));
    $("study").href=control?"#suite="+key+"&task="+current.task:"#study=control";
    $("reconstruction").hidden=!control;
    $("axes").hidden=!control;
    for(const button of $("axes").querySelectorAll("[data-axis]")){
      const active=control&&!!other&&vary(button.dataset.axis)===other;
      button.setAttribute("aria-pressed",String(active));
    }
    const candidates=sameStart();
    $("compare").hidden=!candidates.length;
    pressed("compare",!!other);
    set("compare",other?L("Exit comparison","退出对照"):L("Compare instructions","同初态对照"));
    $("compare-options").hidden=!other;
    $("against").replaceChildren(...candidates.map(row=>new Option(brief(row),row.task)));
    if(other)$("against").value=String(other.task);
    $("prompts").replaceChildren();
    for(const row of [current,other]){
      if(!row)continue;
      const sentence=document.createElement("p");
      sentence.lang="en";
      if(other){
        const mark=document.createElement("b");mark.textContent=row===current?"A":"B";sentence.append(mark);
      }
      appendPrompt(sentence,row);$("prompts").append(sentence);
    }
    let identity=idOf(current);
    if(other){
      identity=L("Same start · A and B","相同初态 · A 与 B");
      if(control)identity=current.ref.demo_id===other.ref.demo_id?
        L("Same start · Demo ","相同初态 · 示教 ")+current.ref.demo_id:
        L("A · Demo ","A · 示教 ")+current.ref.demo_id+L("　B · Demo ","　B · 示教 ")+other.ref.demo_id;
    }
    set("identity",identity);
    $("pair-tools").hidden=!other;
    set("asset-heading",other?L("Recording A","实录 A"):L("Use this recording","使用这条实录"));
    set("edit-label",other?L("Open both in Studio","用 Studio 打开两题"):L("Open in Studio","用 Studio 打开"));
    set("clock-note",other?
      L("The CSV aligns both tool paths until the shorter recording ends. Open both tasks in Studio and choose Task list → Make editable.",
        "双轨迹 CSV 按控制步对齐，截止到较短回合的末态。在 Studio 中打开两题后，选择「任务清单 → 转为可编辑副本」。"):
      candidates.length?L("Choose another instruction to keep the same time and starting layout.","切换指令可保留同一初态与当前播放时刻。"):
      L("The curve shows jaw opening before each command. Select a command change to inspect that frame.",
        "曲线为每次发出指令前的夹爪开口。点击指令切换时刻可查看对应画面。"));
    $("edit").href=studioLink(other?[current,other]:[current]);
    $("video").href=current.video;
    set("video","MP4 · "+(current.bytes/1e6).toFixed(2)+" MB ↓");
    if(jsonURL)URL.revokeObjectURL(jsonURL);
    jsonURL=URL.createObjectURL(new Blob([JSON.stringify(current.ref,null,2)+"\n"],{type:"application/json"}));
    $("json").href=jsonURL;$("json").download=key+"-"+pad(current.task)+(control?"-d"+current.ref.demo_id:"")+".json";
    const card=control?CONTROL_SCENE.download:SAMPLES[key];
    set("sample-title",control?L("Get all eight demonstrations","下载八条完整示教"):L("Try one HDF5 episode","试读一条完整示教"));
    set("sample-info",control?L(
      "One HDF5 file with 1,600 actions and 88 recorded camera pairs, plus eight videos, the task set and a Python reader.",
      "一个 HDF5 文件，包含 1,600 个动作和 88 对原始相机画面。另附八段视频、任务集和 Python 读取脚本。"):
      suites[key].title+" · "+L("Train 00 · Demo 0. Includes the original desk and wrist images, actions, final observation and a Python reader.",
      "训练第 0 题的第 0 条示教。包含原始双相机画面、动作、末态及 Python 读取示例。"));
    set("sample-read","python -m pip install h5py numpy\npython "+(control?"read_scene":"read_demo")+".py");
    const base=document.querySelector('meta[name="samples-base"]')?.content||"https://laili-l.github.io/COLORS/";
    $("sample").href=base+"downloads/samples/"+card.file;
    set("sample",(control?L("Scene ZIP","场景 ZIP"):L("Sample ZIP","示例 ZIP"))+" · "+(card.bytes/1e6).toFixed(1)+" MB ↓");
    $("scene-links").hidden=$("scene-pack").hidden=!control;
    if(control){
      $("edit-scene").href=studioLink(list());
      $("scene-pack").href=$("sample").href;
      set("scene-pack",L("Download this scene","下载完整场景")+" · "+(card.bytes/1e6).toFixed(1)+" MB ↓");
    }
    set("checksum","SHA-256  "+card.sha256);
    set("fetch-code","colors-bench fetch --suite "+key+" --task-id "+current.task);
    set("example-code",[
      "import colors",'suite = colors.load("'+key+'", split="train")',
      "with suite.open_demo("+current.task+", "+current.ref.demo_id+") as episode:",
      control?"    batch = episode.decisions(wrist=True)":"    batch = episode.read(0, 8, wrist=True)",
      '    print(batch["actions"].shape)'
    ].join("\n"));
    showCamera();drawTrace();frame(step);playLabel();
  }
  function show(name,row,t=0,pair=null,useStudy=control){
    pause();
    $("video-error").hidden=$("feedback").hidden=true;
    if(key!==name||control!==useStudy)$("filter").value="";
    control=useStudy;
    key=name;current=row;other=sameStart().includes(pair)?pair:null;
    $("collection").value=key;
    step=t;present();
    attach(primary,current);
    attach(secondary,other);
  }
  function localize(){
    document.documentElement.lang=chinese?"zh-CN":"en";
    document.title=L("Demonstrations","示教实录")+" · COLORS Benchmark";
    for(const [node,en,zh] of labels)node.textContent=L(en,zh);
    for(const [node,en,zh] of accessible)node.setAttribute("aria-label",L(en,zh));
    set("locale",L("中文","English"));$("locale").lang=L("zh-CN","en");
    $("filter").placeholder=L("Search tasks","搜索任务");
    $("back").title=L("Previous frame (←)","上一帧 (←)");
    $("next").title=L("Next frame (→)","下一帧 (→)");
    if(current)present();
  }
  function hash(){
    const params=new URLSearchParams({suite:key,task:current.task,step});
    if(control)params.set("study","control");
    if(other){params.set("with",other.task);params.set("view",camera);}
    return "#"+params;
  }
  function restore(){
    const p=new URLSearchParams(location.hash.slice(1));
    const study=p.get("study")==="control";
    const name=study?CONTROL_SCENE.suite:Object.hasOwn(suites,p.get("suite"))?p.get("suite"):Object.keys(suites)[0];
    const rows=study?CONTROL_SCENE.rows:suites[name].rows;
    const find=k=>p.has(k)?rows.find(r=>r.task===Number(p.get(k))):null;
    const featured=study&&!p.has("task");
    camera=p.get("view")==="wrist"?"wrist":"desk";
    const first=featured?rows.find(r=>r.task===4):find("task");
    const second=featured?rows.find(r=>r.task===44):find("with");
    show(name,first||rows[0],featured&&!p.has("step")?55:Number(p.get("step")),second,study);
  }
  $("copyLink").onclick=async()=>{
    const url=(location.protocol==="file:"?"https://laili-l.github.io/COLORS/recordings.html":
      location.origin+location.pathname)+hash();
    let message;
    try{await navigator.clipboard.writeText(url);message=L("Link copied.","已复制链接。");}
    catch{message=url;}
    set("feedback",message);$("feedback").hidden=false;
  };
  function download(name,body,type){
    const anchor=document.createElement("a");
    const url=URL.createObjectURL(new Blob([body],{type}));
    anchor.href=url;anchor.download=name;anchor.click();
    setTimeout(()=>URL.revokeObjectURL(url),1500);
  }
  const fields=["ee_x_mm","ee_y_mm","ee_z_mm","jaw_opening_mm","gripper_command"];
  const csv=(name,rows)=>download(name+".csv",rows.map(r=>r.join(",")).join("\r\n")+"\r\n","text/csv;charset=utf-8");
  $("csv").onclick=()=>csv(key+"-"+pad(current.task)+"-demo-"+current.ref.demo_id,[
    ["step","time_s",...fields],...current.trace.map((values,t)=>[t,seconds(t),...values])
  ]);
  const pairName=()=>control?key+"-"+pad(current.task)+"-d"+current.ref.demo_id+"-"+pad(other.task)+"-d"+other.ref.demo_id:
    key+"-"+pad(current.task)+"-"+pad(other.task)+"-demo-0";
  function taskSet(rows){
    return {version:"colors-task-set-1",kind:"task_set",tasks:rows.map(row=>row.ref)};
  }
  function studioLink(rows){
    const fragment=rows.length===1?"#task=":"#tasks=";
    const value=rows.length===1?rows[0].ref:taskSet(rows);
    return "downloads/COLORS-Studio-Web.html"+fragment+encodeURIComponent(JSON.stringify(value));
  }
  function saveTasks(stem,rows){
    download(stem+".json",JSON.stringify(taskSet(rows),null,2)+"\n","application/json");
  }
  $("pair-tasks").onclick=()=>{if(other)saveTasks(pairName(),[current,other]);};
  $("all-tasks").onclick=()=>{if(control)saveTasks("colors_matched-control-8",list());};
  $("pair-csv").onclick=()=>{
    if(!other)return;
    const rows=[["step","time_s","a_task_id","b_task_id",
      ...fields.map(f=>"a_"+f),...fields.map(f=>"b_"+f),"ee_distance_mm"]];
    for(let t=0;t<=stopAt();t++)
      rows.push([t,seconds(t),current.task,other.task,...current.trace[t],...other.trace[t],separation(t)]);
    csv(pairName(),rows);
  };
  $("pair-swap").onclick=()=>{if(other)show(key,other,step,current);};
  $("locale").onclick=()=>{
    chinese=!chinese;localize();
    try{localStorage.setItem(preference,document.documentElement.lang);}catch{/* optional */}
  };
  $("filter").oninput=library;
  $("collection").replaceChildren(...Object.entries(suites).map(([k,s])=>new Option(s.title,k)));
  $("collection").onchange=e=>show(e.target.value,suites[e.target.value].rows[0],0,null,false);
  $("study").onclick=e=>{
    if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey&&$("study").hash===location.hash){
      e.preventDefault();restore();
    }
  };
  for(const button of $("axes").querySelectorAll("[data-axis]")){
    button.onclick=()=>{if(control)show(key,current,step,vary(button.dataset.axis));};
  }
  $("compare").onclick=()=>show(key,current,step,other?null:(control?vary("color"):sameStart()[0]));
  $("against").onchange=e=>show(key,current,step,sameStart().find(row=>row.task===Number(e.target.value)));
  for(const angle of ["desk","wrist"])$(angle).onclick=()=>{camera=angle;showCamera();};
  $("rate").onchange=()=>primary.playbackRate=secondary.playbackRate=Number($("rate").value);
  $("play").onclick=toggle;
  $("stage").onclick=e=>{if(!e.target.closest("#video-error"))toggle();};
  $("retry").onclick=()=>show(key,current,step,other);
  $("scrub").oninput=e=>seek(e.target.valueAsNumber);
  $("back").onclick=()=>seek(step-1);
  $("next").onclick=()=>seek(step+1);
  document.addEventListener("keydown",e=>{
    if(e.defaultPrevented||e.altKey||e.metaKey||e.ctrlKey||e.shiftKey||e.isComposing||
       e.target.closest("select,input,textarea,summary,a,[contenteditable]"))return;
    // Keep native Space / Enter activation on buttons after a mouse or keyboard selection.
    const button=e.target.closest("button");
    if(button&&(e.key===" "||!button.closest("#player,#takes")))return;
    if(e.key==="ArrowRight")seek(step+1);
    else if(e.key==="ArrowLeft")seek(step-1);
    else if(e.key==="Home")seek(0);
    else if(e.key==="End")seek(stopAt());
    else if(e.key===" "){if(!e.repeat)toggle();}
    else return;
    e.preventDefault();
  });
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&playing)seek(step);});
  window.addEventListener("hashchange",restore);
  localize();restore();
})();
