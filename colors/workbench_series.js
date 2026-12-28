// Optional study module, installed before localization. A classic-only build
// ships the shared library, editor and viewer without this module or its data.
Object.assign(translations,{
  "配对实验": "Matched studies",
  "训练数据": "Training data",
  "训练任务": "Task",
  "示教编号": "Demo",
  "上一条指令": "Previous instruction",
  "下一条指令": "Next instruction",
  "同一初态下的指令": "Instructions from this start",
  "本地数据": "Local data",
});
$("libraryHeader").classList.add("second");
$("legend").insertAdjacentHTML("afterend",'<span id="recordingClock"></span>');
$("libraryHeader").insertAdjacentHTML("beforebegin",`
    <div class="sectionTitle" id="matchedHeader"><h2>配对实验</h2><span id="matchedCount"></span></div>
    <div class="studyMenu" id="matchedStudies"></div>
    <button class="entry" id="openTraining" aria-pressed="false"><strong>训练数据</strong><small id="trainCount"></small></button>
`);
$("compareTools").insertAdjacentHTML("afterend",`
    <div class="row" id="trainingTools" hidden>
      <label for="trainTask">训练任务</label>
      <select id="trainTask"></select>
      <label for="trainDemo">示教编号</label>
      <select id="trainDemo"></select>
    </div>
`);
$("variants").insertAdjacentHTML("afterend",`
    <div class="row" id="sameScene" hidden>
      <button id="prevPrompt" class="tool" aria-label="上一条指令"></button>
      <select id="trainPrompt" aria-label="同一初态下的指令"></select>
      <button id="nextPrompt" class="tool" aria-label="下一条指令"></button>
      <button class="minimal" id="trainingFetch">复制取数命令</button>
      <button class="minimal" id="trainingHelp">本地数据</button>
    </div>
`);
$("classicGuide").insertAdjacentHTML("beforebegin",`<p id="trainingGuide"></p>`);
extension.icons=glyphs=>{
  glyphs.prevPrompt=glyphs.back;
  glyphs.nextPrompt=glyphs.next;
};
extension.install=()=>{
  let trainingIndex=null,lastTraining=null,resumeTraining=false;
  const matchedLocations=new Map();

  function sceneName(scene){
    const factors=scene.rows.slice(0,8).map(r=>r.cell);
    const rotation=scene.family.split("-").at(-1).toUpperCase();
    const cues=[colorLabel,x=>shapes[x],goalName].map((format,k)=>
      [...new Set(factors.map(f=>format(f[k])))].join("/"));
    return [rotation,...cues].join(" · ");
  }
  function description(key,factor){
    if(factor==="layout")return L("Keep the instruction fixed and move every object to a different slot.","保持指令不变，把每个物体移到不同位置。");
    return key==="crossed"?
      L("One cue changes. Only one combination was seen in training.","同一初态只换一个条件。一个组合在训练中见过，另一个留出。"):
      L("One cue changes. Both combinations were seen in training or both were held out.","同一初态只换一个条件。两个组合均在训练中见过，或均留出。");
  }
  // Each rotation carries eight prompts in binary order. A fourth bit
  // selects its paired rotation while keeping the instruction unchanged.
  const bits=Object.entries({...catalog.bits,layout:8});
  for(const group of catalog.scenes){
    const key=group.regime;
    if(!studies.has(key)){
      studies.set(key,{
        key, title:catalog.title, scenes:[], difficulty:catalog.difficulty,
        menu:"matchedStudies", showFactor:true, sceneName,
        label:()=>key==="crossed"?L("Crossed pairs","跨分区配对"):L("Control pairs","同分区配对"),
        description:factor=>description(key,factor),
        range:a=>a<8?[0,8]:[8,16],
        alternatives:a=>bits.map(([key,mask])=>({key,id:a^mask})),
      });
    }
    const study=studies.get(key);
    const rows=group.layouts.flatMap((layout,index)=>layout.prompts.map(p=>({
      ...p,objects:layout.objects,scene:index
    })));
    const position=study.scenes.length;
    rows.forEach((row,a)=>matchedLocations.set(row.ref.episode_id,{study,position,a}));
    study.scenes.push({rows,family:group.family});
  }
  extension.initial=studies.get("crossed");
  extension.referenceLabel=ref=>{
    if(ref.kind==="demonstration"&&ref.suite===catalog.name){
      const cell=trainingData().prompts[ref.task_id].cell;
      return targetLabel(...cell)+" · #"+ref.task_id+L(" demo "," 示教 ")+ref.demo_id;
    }
    const loc=matchedLocations.get(ref.episode_id);
    if(!loc)return "";
    const {cell}=loc.study.scenes[loc.position].rows[loc.a];
    return targetLabel(...cell)+" · "+loc.study.label()+" · "+pad(loc.position+1)+" / "+pad(loc.a+1);
  };
  extension.localize=()=>{
    text("matchedCount",catalog.scenes.length);
    text("trainCount",catalog.training.join(" × "));
    text("trainingGuide",L(
      "Open Training data in Compare and choose a task and demo. Copy the fetch command and run it from the Studio working directory. To store the paired files separately, set COLORS_MATCHED_DATA. "+catalog.title+" records both cameras at 20 Hz for demo 00 of every task and at 1 Hz for the remaining demos. Actions run at 20 Hz throughout.",
      "从对照进入训练数据，选择任务和示教编号。复制取数命令，在启动 Studio 的目录里运行。配对数据另存时可指定 COLORS_MATCHED_DATA。"+catalog.title+" 每项任务的 00 号示教保留 20 Hz 双相机实录，其余示教保留 1 Hz 双相机实录。所有动作均为 20 Hz。"
    ));
  };
  extension.paint=()=>{
    document.body.classList.toggle("training",!!preview);
    ["trainingTools","sameScene"].forEach(id=>show(id,!!preview));
    pressed($("openTraining"),!!preview);
  };
  extension.resume=()=>{
    if(!resumeTraining)return false;
    $("openTraining").click();
    return true;
  };
  extension.reset=()=>{resumeTraining=false;};
  extension.acceptsLink=ref=>ref?.kind==="matched";
  extension.lookup=ref=>{
    if(ref.kind==="demonstration")return trainingData().select(ref.task_id,ref.demo_id);
    const loc=matchedLocations.get(ref.episode_id);
    return loc.study.scenes[loc.position].rows[loc.a];
  };
  extension.propItems=ref=>extension.lookup(ref).objects;
  extension.propLayouts=function*(){
    for(const [id,row] of catalog.validation.entries())
      yield ["val",id,"base","",row.objects];
    for(const scene of catalog.scenes)for(const layout of scene.layouts){
      for(const prompt of layout.prompts)
        yield [prompt.split,prompt.ref.episode_id,"base","",layout.objects];
    }
    const index=trainingData();
    for(let task=0;task<index.prompts.length;task++)for(let demo=0;demo<index.repeats;demo++)
      yield ["train",task,"demo",demo,index.select(task,demo).objects];
  };
  extension.restore=(data,checkOnly)=>{
    if(data?.kind==="matched"){
      const location=matchedLocations.get(data.episode_id);
      const ref=location?.study.scenes[location.position].rows[location.a].ref;
      ensure(ref&&Object.keys(ref).length===Object.keys(data).length&&
        Object.entries(ref).every(([key,value])=>data[key]===value),
        L("This paired task is not in the evaluation catalog.","这条配对任务不在评测目录中。"));
      if(!checkOnly)openPair(location);
      return true;
    }
    if(data?.kind==="demonstration"&&data.suite===catalog.name){
      const entry=trainingData().select(data.task_id,data.demo_id);
      ensure(entry&&Object.keys(entry.ref).length===Object.keys(data).length&&
        Object.entries(entry.ref).every(([key,value])=>data[key]===value),
        L("Demo reference does not match the training catalog.","示教引用与当前训练清单不符。"));
      if(!checkOnly)openTraining(data.task_id,data.demo_id);
      return true;
    }
    return false;
  };

  // The lightweight training index is opened on demand. A scene stores its
  // four object positions once, even when eight recordings share that start.
  function studioTraining(source, version) {
    "use strict";
    const {name, prompts, repeats, styles, scenes} = source;
    const locations = prompts.map(() => Array(repeats));
    for (const scene of scenes) {
      scene.demos.forEach(([task, demo], index) => {
        locations[task][demo] = {scene, index};
      });
    }
    function select(task_id, demo_id) {
      if (!Number.isInteger(task_id) || !Number.isInteger(demo_id)) return;
      const location = locations[task_id]?.[demo_id];
      if (!location) return;
      const {scene, index} = location;
      const episode_id = scene.family + scene.demos[index][2];
      const ref = {version, kind:"demonstration", suite:name, task_id, demo_id, episode_id};
      const objects = scene.slots.map(([style,x,y]) => ({...styles[style], xy:[x,y]}));
      return {ref, scene, index, objects, ...prompts[task_id]};
    }
    function promptCount(taskId, demoId) {
      return locations[taskId][demoId].scene.demos.length;
    }
    return {name, prompts, repeats, select, promptCount};
  }

  function trainingData(){
    if(!trainingIndex)trainingIndex=studioTraining(JSON.parse($("trainingData").textContent),settings.version);
    return trainingIndex;
  }
  function cameraRate(id){
    return movie?.camera_hz??(id===0?20:1);
  }
  function playbackHint(){
    const rate=cameraRate(preview.ref.demo_id);
    text("cameraRate","2 × "+rate+" Hz");
    text("recordingClock",L("Cameras "+rate+" Hz · Controls 20 Hz","双相机 "+rate+" Hz · 控制 20 Hz"));
    if(!canPlay)return L("Set COLORS_DATA to your HDF5 directory before starting local Studio.","启动本机 Studio 前，将 COLORS_DATA 指向 HDF5 目录。");
    return rate===20?L("20 Hz camera pairs, previewed at 4 fps.","双相机实录为 20 Hz，预览每秒 4 帧。"):
      L("1 Hz camera pairs with 20 Hz actions.","双相机实录为 1 Hz，控制为 20 Hz。");
  }
  function openTraining(taskId=0,demoId=0){
    const entry=trainingData().select(taskId,demoId);
    ensure(entry,L("Unknown training demo.","这条示教不在训练集中。"));
    comparison=null;
    editing=false;
    const [color,shape,goal]=entry.cell;
    const focus=entry.objects.findIndex(o=>o.color===color&&o.shape===shape);
    const {suite,task_id,demo_id}=entry.ref;
    preview={
      ...entry, render:renderTraining, overlay:{focus,goal:catalog.goals[goal]},
      hint:playbackHint,
      code:"import colors\n\nsuite = colors.load("+JSON.stringify(suite)+", split=\"train\")\n"+
        "with suite.open_demo("+task_id+", "+demo_id+") as episode:\n"+
        "    sample = episode.read(wrist=True) if episode.dense else episode.decisions(wrist=True)\n    print(sample[\"actions\"].shape)"
    };
    lastTraining=entry.ref;
    resumeTraining=true;
    paint();
  }
  function choosePrompt(index){
    const options=preview.scene.demos;
    const [task,demo]=options[(index+options.length)%options.length];
    openTraining(task,demo);
  }
  function renderTraining(){
    const {ref,scene,index:answer,language}=preview;
    const {prompts,repeats}=trainingData();
    const label=task=>targetLabel(...prompts[task].cell);
    document.querySelectorAll("[data-study]").forEach(node=>pressed(node,false));
    text("title",catalog.title);
    text("infoTitle",L("Training data","训练数据"));
    text("activeSide",L("Demo ","示教 ")+ref.demo_id);
    text("question",L("Choose among four or eight instructions for the same start.",
      "在相同初态下切换四条或八条指令。"));
    renderDifficulty(catalog.difficulty);
    const taskMenu=$("trainTask"), demoMenu=$("trainDemo");
    if(taskMenu.dataset.lang!==document.documentElement.lang){
      taskMenu.replaceChildren(...prompts.map((_,task)=>
        new Option(String(task).padStart(3,"0")+" · "+label(task),task)));
      taskMenu.dataset.lang=document.documentElement.lang;
    }
    const menuKey=ref.task_id+"-"+chinese;
    if(demoMenu.dataset.key!==menuKey){
      demoMenu.replaceChildren();
      const groups=new Map();
      for(let i=0;i<repeats;i++){
        const n=trainingData().promptCount(ref.task_id,i);
        if(!groups.has(n)){
          const group=document.createElement("optgroup");
          group.label=n+L(" prompts per scene"," 条指令共用初态");
          demoMenu.append(group);groups.set(n,group);
        }
        groups.get(n).append(new Option(pad(i)+" · "+(i===0?20:1)+" Hz",i));
      }
      demoMenu.dataset.key=menuKey;
    }
    taskMenu.value=ref.task_id;
    taskMenu.title=language;
    demoMenu.value=ref.demo_id;
    $("trainPrompt").replaceChildren(...scene.demos.map(([task],i)=>
      new Option((i+1)+" / "+scene.demos.length+" · "+label(task),i)));
    $("trainPrompt").value=answer;
    $("trainPrompt").title=language;
    instruction($("language"),language);
    text("queryKind",L("Same start · "+scene.demos.length+" prompts","相同初态 · "+scene.demos.length+" 条指令"));
    $("variants").replaceChildren();
    $("info").replaceChildren();
    field(L("Training tasks","训练任务"),prompts.length);
    field(L("Demos per task","每题示教"),repeats);
    field(L("Total demos","示教总数"),(prompts.length*repeats).toLocaleString("en-US"));
    field(L("Desk + wrist","桌面与腕部相机"),"2 × "+cameraRate(ref.demo_id)+" Hz");
    $("info").lastElementChild.id="cameraRate";
    field(L("Actions","控制"),"20 Hz");
    text("receipt",ref.suite+" · train\ntask_id = "+ref.task_id+", demo_id = "+ref.demo_id+"\n"+ref.episode_id);
  }
  $("openTraining").onclick=()=>openTraining(lastTraining?.task_id,lastTraining?.demo_id);
  $("trainTask").onchange=e=>openTraining(Number(e.target.value),0);
  $("trainDemo").onchange=e=>openTraining(preview.ref.task_id,Number(e.target.value));
  $("trainPrompt").onchange=e=>choosePrompt(Number(e.target.value));
  $("prevPrompt").onclick=()=>choosePrompt(preview.index-1);
  $("nextPrompt").onclick=()=>choosePrompt(preview.index+1);
  $("trainingFetch").onclick=()=>copyFetch(preview.ref.suite,preview.ref.task_id);
  $("trainingHelp").onclick=()=>{
    $("guide").showModal();
    $("trainingGuide").scrollIntoView({block:"center"});
  };
};
