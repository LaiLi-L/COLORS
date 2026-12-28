// Editable copies use the same object slots and placement relations as TaskProgram.
const isScene = d => d?.kind === "scene";
const sceneRules=JSON.parse($("sceneRules").textContent);
function sceneArena(name){
  return ["colors_order_language","colors_length"].includes(name)?"pads":"station";
}
const editableName=d=>isScene(d)?d.suite:"CUBES-COLORS";
const startSlot=d=>isScene(d)?d.steps[0][0]:d.colors.indexOf(d.target);
const sceneTitle=name=>details[name]?.title||suites.find(s=>s.name===name)?.title||catalog.title;
const isSource=name=>typeof name==="string"&&name!=="CUBES-COLORS"&&
  (suites.some(s=>s.name===name)||catalog.name===name);
const rgbFor=(d,i)=>sceneRules.tones[d.colors[i]][d.tones[i]];
const sceneObjects=d=>d.positions_mm.map((xy,i)=>({
  id:"obj"+i,xy,color:d.colors[i],rgb:rgbFor(d,i),shape:d.shapes[i],size:sceneRules.dimensions[d.shapes[i]][0]
}));
function fromObjects(name,items,plan,language){
  // The view sorts objects by X. Exported references use stable simulator IDs.
  const list=items.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const tones=list.map(o=>Object.keys(sceneRules.tones[o.color]).find(k=>
    sceneRules.tones[o.color][k].every((v,i)=>v===o.rgb[i])));
  const steps=plan.map(([id,rel,anchor])=>[list.findIndex(o=>o.id===id),
    /^(pad|obj)/.test(anchor)?anchor:rel]);
  return {version:settings.version,kind:"scene",suite:name,
    colors:list.map(o=>o.color),shapes:list.map(o=>o.shape),tones,positions_mm:list.map(o=>o.xy.slice()),steps,
    wording:name==="colors_order_language"&&language.startsWith("Before you ")?"reversed-mention":"direct"};
}
function fromRow(name,row,key=row.variant,recording=null){
  if(row.draft){
    const d=copy(row.draft);
    if(recording){d.seed=recording.seed;d.target=recording.target;}
    else if(key==="swap"){
      const k=d.colors.indexOf(d.target),other=(k+1)%d.colors.length;
      [d.colors[k],d.colors[other]]=[d.colors[other],d.colors[k]];
    }else d.target=key;
    return d;
  }
  const v=recording||row.variants[key];
  return draftFromPrompt(name,v.objects||row.objects,v);
}
function draftFromPrompt(name,objects,{plan,cell,language}){
  if(plan)return fromObjects(name,objects,plan,language);
  const [color,shape,goal]=cell;
  const target=objects.find(o=>o.color===color&&o.shape===shape);
  return fromObjects(name,objects,[[target.id,goal,""]],language);
}
// Resolve an already validated reference without changing the displayed task.
function fromReference(ref){
  const suite=suites.find(s=>s.name===ref.suite);
  if(suite){
    const demo=ref.kind==="demonstration";
    const row=suite.sections[demo?"train":ref.split][ref.task_id];
    return fromRow(suite.name,row,ref.variant,demo?row.demos[ref.demo_id]:null);
  }
  const prompt=extension.lookup(ref);
  return draftFromPrompt(catalog.name,prompt.objects,prompt);
}
function fromSelection(){return fromReference(config());}
function sceneShade(d,i){
  const matches=d.colors.flatMap((c,k)=>c===d.colors[i]&&d.shapes[k]===d.shapes[i]?[k]:[]);
  if(matches.length===1)return "";
  const other=matches.find(k=>k!==i);
  ensure(matches.length===2&&d.tones[i]!==d.tones[other],
    L("Give the target a distinct color, shape or shade.","目标不唯一，请调整颜色、形状或色调。"));
  const sum=k=>rgbFor(d,k).reduce((a,b)=>a+b,0);
  return sum(i)<sum(other)?"darker":"lighter";
}
function sceneSelector(d,i){
  const shade=sceneShade(d,i);
  return "the "+(shade?shade+" ":"")+d.colors[i]+" "+sceneRules.nouns[d.shapes[i]];
}
function sceneLanguage(d){
  const order=d.suite==="colors_order_language";
  const clauses=d.steps.map(([i,g])=>{
    const support=g.startsWith("obj"), pad=g.startsWith("pad");
    const verb=g==="hold"?"lift and hold":support?"stack":pad?(order?"put":"stack"):"place";
    const phrase=support?"on "+sceneSelector(d,Number(g.slice(3))):sceneRules.goals[g];
    return verb+" "+sceneSelector(d,i)+" "+phrase;
  });
  const [a,b,c,last]=clauses;
  if(order&&clauses.length===4)return d.wording==="reversed-mention"
    ?"Before you "+b+", "+a+". Next "+c+", and last "+last+"."
    :"First "+a+", then "+b+", then "+c+", and finally "+last+".";
  if(d.suite==="colors_twins"&&clauses.length===2){
    const [[i,g],[j,base]]=d.steps;
    if(base==="obj"+i)return "Move "+sceneSelector(d,i)+" "+sceneRules.goals[g]+
      ", then stack "+sceneSelector(d,j)+" on that "+sceneRules.nouns[d.shapes[i]]+".";
  }
  return clauses.length===1?a[0].toUpperCase()+a.slice(1)+".":"First "+clauses.join(", then ")+".";
}
function validateScene(d){
  const r=sceneRules, ok=(obj,k)=>typeof k==="string"&&Object.hasOwn(obj,k);
  ensure(d.version===settings.version&&isSource(d.suite)&&Object.keys(d).sort().join(" ")===
    "colors kind positions_mm shapes steps suite tones version wording",
    L("Choose a scene from a supported suite.","请选择支持的场景套件。"));
  const n=d.colors?.length, count=d.steps?.length, arena=sceneArena(d.suite);
  ensure(n>=1&&n<=r.max_items&&[d.colors,d.shapes,d.tones,d.positions_mm].every(a=>Array.isArray(a)&&a.length===n),
    L("Use one to five objects.","请选择 1 至 5 个物体。"));
  ensure(Array.isArray(d.steps)&&count>=1&&count<=n&&
    (d.wording==="direct"||d.wording==="reversed-mention"&&d.suite==="colors_order_language"&&count===4),
    L("Check step count and wording.","请检查步骤数量和措辞。"));
  const distance=([x,y],[u,v])=>Math.hypot(x-u,y-v);
  d.positions_mm.forEach((point,i)=>{
    const color=d.colors[i], shape=d.shapes[i];
    ensure(ok(r.tones,color)&&ok(r.tones[color],d.tones[i])&&ok(r.dimensions,shape),
      L("Choose a listed color, shape and shade.","请从列表选择颜色、形状和色调。"));
    ensure(Array.isArray(point)&&point.length===2&&point.every((v,j)=>
      Number.isFinite(v)&&v>=r.limits[j][0]&&v<=r.limits[j][1]&&Number(v.toFixed(3))===v),
      L("Keep coordinates inside the table, with up to three decimal places.","坐标应在桌面范围内，最多三位小数。"));
    const [w,h]=r.dimensions[shape];
    for(const [x,y,a,b] of r.fixtures[arena])
      ensure(Math.abs(point[0]-x)>=(w+a)/2+1||Math.abs(point[1]-y)>=(h+b)/2+1,
        L("Leave at least 1 mm around the fixtures.","与固定道具至少间隔 1 mm。"));
    for(const before of d.positions_mm.slice(0,i))
      ensure(distance(point,before)>=89,L("Keep object centers at least 89 mm apart.","物体中心间距至少为 89 mm。"));
  });
  const used=new Map(), occupied=new Set(), goals=[];
  d.steps.forEach((row,k)=>{
    ensure(Array.isArray(row)&&row.length===2,L("Each step needs a target and destination.","每步需指定物体和目标。"));
    const [i,g]=row;
    ensure(Number.isInteger(i)&&i>=0&&i<n&&!used.has(i)&&typeof g==="string",
      L("Choose a different object for each step.","每步请选择不同的物体。"));
    sceneSelector(d,i);
    if(g==="hold")ensure(k===count-1,L("Hold must come last.","保持动作须在最后一步。"));
    else if(/^obj[0-4]$/.test(g)){
      const j=Number(g.slice(3)), base=d.shapes[j], upper=d.shapes[i];
      ensure(used.has(j)&&!["hold","inside"].includes(used.get(j))&&!occupied.has(j)&&
        ["cube","cuboid"].includes(base)&&!["sphere","triangular_prism"].includes(upper)&&
        r.dimensions[upper][1]<=r.dimensions[base][1],
        L("Stack on a clear, stable block placed in an earlier step.","请叠放在前面已放稳且顶部空闲的方块或长方体上。"));
      occupied.add(j);
    }else{
      ensure(r[arena].includes(g),L("Choose a destination on this table.","请从当前桌面选择目标。"));
      const p=r.centers[g];
      ensure(goals.every(q=>distance(p,q)>=90),L("Keep destinations at least 90 mm apart.","落点中心间距至少为 90 mm。"));
      ensure(d.positions_mm.every(q=>distance(p,q)>=75),L("Keep starts 75 mm from destinations.","初始位置距落点至少 75 mm。"));
      goals.push(p);
    }
    used.set(i,g);
  });
}
function tryScene(d,fn){
  const row=copy(d);
  try{fn(row);validateScene(row);return row;}
  catch(e){if(e instanceof TypeError)throw e;return null;}
}
function sceneOverlay(d){
  const [focus,key]=d.steps[editorEntry.step];
  let g=key;
  while(g.startsWith("obj"))g=d.steps.find(([i])=>"obj"+i===g)[1];
  return {focus,goal:sceneRules.centers[g]};
}

// Step edits change a draft atomically. Swapping two occupied slots keeps both
// steps, while the validation pass protects the order of stacked objects.
function swapStep(d,k,col,value){
  const from=d.steps[k][col], other=d.steps.findIndex(row=>row[col]===value);
  if(other>=0)d.steps[other][col]=from;
  d.steps[k][col]=value;
}
function stepChange(fn,k=editorEntry.step){
  const d=copy(draft);
  try{
    fn(d);
    if(d.steps.length!==4)d.wording="direct";
    validateScene(d);
  }catch(err){renderEditor();msg(err.message,true);return;}
  if(JSON.stringify(d)===JSON.stringify(draft))return;
  remember(draft,selected);
  editorEntry.step=k; draft=d; selected=d.steps[k][0];
  paint();
}
function selectStep(k){
  editorEntry.step=k;
  selected=draft.steps[k][0];
  if(!$("photo").hidden)switchView(false);
  renderEditor();draw();msg();
}
function stepTargets(d,k){
  return [...sceneRules[sceneArena(d.suite)],...d.steps.slice(0,k).map(([i])=>"obj"+i),"hold"];
}
function stepLabel(d,g){
  if(!g.startsWith("obj"))return goalName(g);
  const j=Number(g.slice(3));
  return L("Stack on ","叠在 ")+objectLabel(d,j)+L(""," 上");
}
function objectLabel(d,i){
  return pad(i+1)+" · "+colorLabel(d.colors[i])+L(" ","")+shapes[d.shapes[i]];
}
function nextSceneStep(d){
  const free=d.colors.map((_,i)=>i).filter(i=>!d.steps.some(([k])=>i===k));
  const k=d.steps.length-(d.steps.at(-1)[1]==="hold"?1:0);
  if(free.includes(selected))free.sort((a,b)=>(b===selected)-(a===selected));
  for(const i of free)for(const g of stepTargets(d,k)){
    const row=tryScene(d,c=>{c.steps.splice(k,0,[i,g]);c.wording="direct";});
    if(row)return {k,row};
  }
}
function stepMove(direction){
  const k=editorEntry.step, to=k+direction;
  stepChange(d=>{[d.steps[k],d.steps[to]]=[d.steps[to],d.steps[k]];},to);
}
function setStepObject(i){stepChange(d=>swapStep(d,editorEntry.step,0,i));}
$("stepObject").onchange=e=>setStepObject(Number(e.target.value));
$("stepGoal").onchange=e=>stepChange(d=>swapStep(d,editorEntry.step,1,e.target.value));
$("stepEarlier").onclick=()=>stepMove(-1);
$("stepLater").onclick=()=>stepMove(1);
$("stepDelete").onclick=()=>{
  const k=editorEntry.step;
  stepChange(d=>d.steps.splice(k,1),Math.min(k,draft.steps.length-2));
};
$("stepAdd").onclick=()=>{
  const added=nextSceneStep(draft);
  if(added)stepChange(d=>Object.assign(d,added.row),added.k);
};
$("shape").onchange=e=>change(d=>{d.shapes[selected]=e.target.value;});
$("shade").onchange=e=>change(d=>{d.tones[selected]=e.target.value;});
function addSceneObject(){
  change(d=>{
    const color=Object.keys(hues).find(c=>!d.colors.includes(c));
    d.colors.push(color);d.shapes.push("cube");d.tones.push("base");
    d.positions_mm.push([0,0]);
    // Try free slots without shifting the other objects or their destinations.
    for(const y of [-110,-150,-40,10,90,150])for(const x of [0,-230,230,-115,115,-60,60,-170,170]){
      d.positions_mm[d.positions_mm.length-1]=[x,y];
      if(tryScene(d,()=>{}))return;
    }
    throw new Error(L("Move an object to make room first.","请先移动其他物体腾出空间。"));
  },draft.colors.length);
}
function removeSceneObject(){
  change(d=>{
    const index=d.steps.findIndex(([i])=>i===selected);
    ensure(!d.steps.some(([,g])=>g==="obj"+selected),L("Change the stack destination first.","请先更改上层物体的落点。"));
    if(index>=0){
      ensure(d.steps.length>1,L("Choose another target first.","请先更换操作目标。"));
      d.steps.splice(index,1);d.wording="direct";
    }
    for(const a of [d.colors,d.shapes,d.tones,d.positions_mm])a.splice(selected,1);
    d.steps=d.steps.map(([i,g])=>[i-(i>selected),g.startsWith("obj")&&Number(g.slice(3))>selected?"obj"+(Number(g.slice(3))-1):g]);
  },Math.min(selected,draft.colors.length-2));
}
function fillOptions(id,choices,active){
  const el=$(id);
  el.replaceChildren(...choices.map(([key,label,disabled])=>{
    const o=new Option(label,key);o.disabled=!!disabled;return o;
  }));
  el.value=String(active);
  el.title=el.selectedOptions[0]?.text||"";
}
function renderSceneSteps(d){
  const steps=d.steps, k=editorEntry.step, [slot,goal]=steps[k];
  fillOptions("stepObject",d.colors.map((_,i)=>[i,objectLabel(d,i),
    !tryScene(d,c=>swapStep(c,k,0,i))]),slot);
  fillOptions("stepGoal",stepTargets(d,k).map(g=>[g,stepLabel(d,g),
    !tryScene(d,c=>swapStep(c,k,1,g))]),goal);
  $("stepEarlier").disabled=k===0;
  $("stepLater").disabled=k===steps.length-1;
  $("stepDelete").disabled=steps.length===1;
  $("stepAdd").disabled=!nextSceneStep(d);
  const variants=$("variants");
  variants.replaceChildren();
  variants.setAttribute("role","group");
  variants.setAttribute("aria-label",L("Steps","操作步骤"));
  steps.forEach(([i,g],j)=>{
    const el=button(String(j+1),()=>selectStep(j),j===k);
    el.title=objectLabel(d,i)+" → "+stepLabel(d,g);
    el.setAttribute("aria-label",L("Step ","步骤 ")+(j+1)+" · "+el.title);
    el.dataset.step=j;
    const swatch=dot(d.colors[i]);swatch.style.background="rgb("+rgbFor(d,i)+")";
    el.append(swatch);variants.append(el);
  });
  if(d.suite==="colors_order_language"&&steps.length===4){
    const rev=d.wording==="reversed-mention";
    const el=button(L("Reverse mention","反转提及"),()=>change(c=>{c.wording=rev?"direct":"reversed-mention";}),rev);
    el.id="reverseMention";variants.append(el);
  }
  instruction($("language"),sceneLanguage(d));
  text("queryKind",L("Step ","步骤 ")+(k+1)+" / "+steps.length);
  const target=slot===selected;
  text("target",target?L("✓ Target of step ","✓ 当前目标 · 步骤 ")+(k+1):L("Use in step ","设为目标 · 步骤 ")+(k+1));
  $("target").disabled=target;
  $("target").title=$("target").textContent;
  pressed($("target"),target);
}
function renderSceneEditor(){
  const d=draft, n=d.colors.length;
  editorEntry.step=Math.min(editorEntry.step||0,d.steps.length-1);
  const k=editorEntry.step;
  text("eyebrow",L("Custom","自定义"));text("title",sceneTitle(d.suite));
  text("count",n+" / "+sceneRules.max_items);
  $("objectList").replaceChildren();
  d.colors.forEach((c,i)=>{
    const el=button("",()=>{selected=i;renderEditor();draw();},i===selected,"entry");
    el.dataset.object=i;el.dataset.number=pad(i+1);
    el.classList.toggle("goal",i===d.steps[k][0]);
    const label=objectLabel(d,i);
    const summary=document.createElement("span"),title=document.createElement("strong"),coords=document.createElement("small");
    title.textContent=label;coords.textContent=d.positions_mm[i].join(", ")+" mm";
    el.title=label;el.setAttribute("aria-label",label);
    const swatch=dot(c);swatch.style.background="rgb("+rgbFor(d,i)+")";
    summary.append(title,coords);el.append(swatch,summary);$("objectList").append(el);
  });
  $("add").disabled=n===sceneRules.max_items;
  $("remove").disabled=n===1;
  revealSelection("objectList");
  text("objectName",objectLabel(d,selected));
  $("colors").replaceChildren();
  for(const key of Object.keys(hues)){
    const el=button(hues[key][0],()=>setHue(key),key===d.colors[selected]);
    const swatch=dot(key);swatch.style.background="rgb("+sceneRules.tones[key][d.tones[selected]]+")";
    el.dataset.hue=key;el.prepend(swatch);$("colors").append(el);
  }
  fillOptions("shape",Object.entries(shapes),d.shapes[selected]);
  fillOptions("shade",[
    ["base",L("Base","原色")],["near",L("Light 1","浅 1")],["mid",L("Light 2","浅 2")],["far",L("Light 3","浅 3")]
  ],d.tones[selected]);
  text("dimensions",sceneRules.dimensions[d.shapes[selected]].join(" × ")+" mm");
  for(const [i,id] of ["x","y"].entries())[$(id).min,$(id).max]=sceneRules.limits[i];
  updateCoordinates();
  renderSceneSteps(d);
}

// Start from a single catalog task or a contiguous range. Every copy has its
// own reset point. Source tasks and saved links never change in place.
function openTemplate(fromLibrary=false){
  const options=librarySuites().map(s=>[s.name,sceneTitle(s.name)]);
  fillOptions("sceneTemplate",options,fromLibrary?spec.name:editing?editableName(draft):comparison?selectedCase().ref.suite||catalog.name:sceneName());
  templateSplits(fromLibrary);
  $("newScene").showModal();
}
function templateSplits(fromLibrary){
  const s=librarySuites().find(s=>s.name===$("sceneTemplate").value);
  const options=Object.keys(s.splits).map(g=>[g,labels[g]+" · "+s.splits[g]]);
  if(s===extension.library)options.push(["control",L("Control scenes","对照场景")],["crossed",L("Crossed scenes","交叉场景")]);
  fillOptions("sourceSplit",options,fromLibrary?split:s===extension.library?"control":s.splits.test?"test":"diagnostic");
  templateRange(fromLibrary);
}
function templateSource(){
  const name=$("sceneTemplate").value,group=$("sourceSplit").value;
  const s=librarySuites().find(s=>s.name===name);
  if(Object.hasOwn(s.sections,group)){
    const rows=s.sections[group];
    return {count:rows.length,get:i=>fromRow(name,rows[i])};
  }
  const list=studies.get(group).scenes;
  return {count:list.length,get:i=>{
    const first=list[i].rows[0];
    return fromObjects(name,first.objects,first.plan,first.language);
  }};
}
function templateRange(fromLibrary){
  const total=templateSource().count;
  const quota=maxTasks-taskSet.length+Number(freshStart());
  const start=fromLibrary?Math.min(index,total-1):0;
  $("firstTask").max=$("lastTask").max=total-1;
  $("firstTask").value=start;
  $("lastTask").value=fromLibrary?Math.min(total-1,start+quota-1):start;
  const pairs=["control","crossed"].includes($("sourceSplit").value);
  text("sourceRange",(pairs?L("Scene IDs 0–","场景编号 0–"):L("IDs 0–","编号 0–"))+(total-1)+L(" · "+quota+" slots available"," · 可加入 "+quota+" 题"));
  countSelection();
}
function countSelection(){
  const first=$("firstTask").valueAsNumber,last=$("lastTask").valueAsNumber;
  const n=last-first+1;
  const valid=$("firstTask").validity.valid&&$("lastTask").validity.valid&&n>=1&&n<=maxTasks-taskSet.length+Number(freshStart());
  $("createScenes").disabled=!valid;
  text("createScenes",valid?L("Create "+n+(n===1?" copy":" copies"),"创建 "+n+" 个副本"):L("Check ID range","检查编号范围"));
}
function addCopies(rows){
  if(!roomFor(rows.length-Number(freshStart())))return;
  const entries=rows.map(taskEntry);
  if(freshStart()){taskSet=[];starter=null;}
  taskSet.push(...entries);
  activateTask(entries[0]);
  msg(L("Added "+entries.length+" editable "+(entries.length===1?"task.":"tasks."),"已加入 "+entries.length+" 个可编辑任务。"));
}
$("sceneTemplate").onchange=()=>templateSplits(false);
$("sourceSplit").onchange=()=>templateRange(false);
$("firstTask").oninput=$("lastTask").oninput=countSelection;
$("cancelScenes").onclick=()=>$("newScene").close();
$("templateForm").onsubmit=e=>{
  e.preventDefault();countSelection();
  if($("createScenes").disabled)return;
  const source=templateSource(),first=$("firstTask").valueAsNumber,last=$("lastTask").valueAsNumber;
  const rows=Array.from({length:last-first+1},(_,i)=>source.get(first+i));
  $("newScene").close();
  addCopies(rows);
};
$("editSplit").onclick=()=>{
  const rows=spec.sections[split];
  if(rows.length>maxTasks-taskSet.length+Number(freshStart()))openTemplate(true);
  else addCopies(rows.map(row=>fromRow(spec.name,row)));
};
