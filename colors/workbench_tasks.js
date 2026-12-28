// Each editable task owns its selection, reset point and undo/redo stacks.
// Catalog entries retain the exact reference the registry can resolve.
const maxTasks=256, setVersion="colors-task-set-1";
let taskSet=[], editorEntry=null, activeEntry=null, starter=null;
function taskEntry(row){
  if(row.kind!=="cubes"&&!isScene(row))return {ref:copy(row)};
  validate(row);
  return {draft:copy(row),original:copy(row),selected:startSlot(row),step:0,undo:[],redo:[]};
}
function activateTask(entry){
  if(!entry)return;
  activeEntry=entry;
  if(entry.ref){importConfig(entry.ref);return;}
  editorEntry=entry;
  ({draft,original,selected,undo,redo}=entry);
  if(!editing){overhead=true; projection=studioScene(true);}
  comparison=null; preview=null; editing=true;
  paint();
}
function begin(d){
  if(!roomFor(1))return;
  const entry=taskEntry(d);
  taskSet.push(entry);
  activateTask(entry);
}
function roomFor(n){
  const ok=taskSet.length+n<=maxTasks;
  if(!ok)msg(L("A set can contain up to 256 tasks.","一个任务集最多可包含 256 题。"),true);
  return ok;
}
function targetLabel(color,shape,goal){
  return colorLabel(color)+L(" ","")+shapes[shape]+" → "+goalName(goal);
}
function entryLabel(entry,i){
  const prefix=pad(i+1)+" · ", r=entry.ref;
  if(!r){
    const d=entry.draft;
    if(isScene(d)){
      const [slot,g]=d.steps[0];
      const cue=targetLabel(d.colors[slot],d.shapes[slot],g);
      const tone=sceneShade(d,slot);
      const shade=tone==="lighter"?L("Lighter ","浅"):tone==="darker"?L("Darker ","深"):"";
      return prefix+shade+cue+(d.steps.length>1?" +"+(d.steps.length-1):"")+" · "+sceneTitle(d.suite);
    }
    const goal={hold:L("Hold","保持"),inside:L("Tray","托盘"),on:L("Platform","平台"),place:L("Table","桌面")};
    return prefix+colorLabel(d.target)+" → "+goal[d.operation||"hold"];
  }
  const special=extension.referenceLabel?.(r);
  if(special)return prefix+special;
  const title=details[r.suite]?.title||suites.find(s=>s.name===r.suite)?.title||r.suite;
  if(r.kind==="demonstration")return prefix+title+" #"+r.task_id+L(" demo "," 示教 ")+r.demo_id;
  const variant=r.variant&&r.variant!=="main"?" · "+(hues[r.variant]?.[0]||r.variant):"";
  return prefix+title+" · "+(labels[r.split]||r.split)+" #"+r.task_id+variant;
}
function renderTaskSet(){
  const picker=$("taskSelect"), n=taskSet.length;
  const here=editing?editorEntry:activeEntry?.ref?.episode_id===config().episode_id?activeEntry:null;
  const at=taskSet.indexOf(here);
  const items=taskSet.map((e,i)=>new Option(entryLabel(e,i),String(i)));
  if(at<0){
    const placeholder=new Option(n?L("Switch task…","切换任务…"):L("No tasks yet","还未添加任务"),"");
    placeholder.disabled=true;
    items.unshift(placeholder);
  }
  picker.replaceChildren(...items);
  picker.value=at<0?"":String(at);
  picker.title=picker.selectedOptions[0].text;
  picker.disabled=!n;
  text("setCount",String(n));
  $("manageSet").disabled=!n;
  show("duplicateTask",editing);
  const cubesOnly=editing&&!isScene(draft);
  show("expandActions",cubesOnly);
  if(cubesOnly){
    const extra=batchPlan([editorEntry],"actions").count;
    $("expandActions").disabled=!extra||n+extra>maxTasks;
    text("expandActions",extra?L("Create 4 action variants","生成四动作对照"):L("All 4 actions in set","四种动作已齐全"));
  }
  show("addTask",!editing);
  $("deleteTask").disabled=n<2||at<0;
  $("saveSet").disabled=!n;
  for(const id of ["newTask","duplicateTask","addTask","copyTask"])$(id).disabled=n>=maxTasks;
  const library=!editing&&!comparison&&!preview;
  const count=spec.splits[split];
  const cubes=spec.name==="CUBES-COLORS";
  show("addSplit",library&&count<=maxTasks);
  show("editSplit",library&&!cubes);
  if(library){
    const range=count+n-Number(freshStart())>maxTasks;
    text("editSplit",range?L("Edit a range…","编辑指定范围…"):L("Edit all "+count+" tasks","编辑全部 "+count+" 题"));
    $("editSplit").disabled=n===maxTasks;
    $("editSplit").title=L("Create editable copies of task definitions","复制任务定义，逐个编辑");
    text("addSplit",cubes?L("Edit all "+count+" tasks","编辑全部 "+count+" 题"):L("Add all "+count+" tasks","加入全部 "+count+" 题"));
    $("addSplit").title=cubes?L("Copy this split as editable cube tasks","将整个划分复制为可编辑的方块任务"):L("Add this split with its registered IDs","保留注册编号，加入此划分的全部任务");
    $("addSplit").disabled=count+n-(freshStart()?1:0)>maxTasks;
  }
}
function freshStart(){
  return taskSet.length===1&&taskSet[0]===starter&&!starter.undo.length&&!starter.redo.length;
}
$("taskSelect").onchange=e=>activateTask(taskSet[Number(e.target.value)]);
$("newTask").onclick=()=>openTemplate();
$("duplicateTask").onclick=()=>begin(draft);
$("deleteTask").onclick=()=>{
  const at=taskSet.indexOf(activeEntry);
  if(at<0||taskSet.length<2)return;
  if(!window.confirm(L("Remove task ","移除任务 ")+pad(at+1)+L(" from this set?","？")))return;
  taskSet.splice(at,1);
  if(editorEntry===activeEntry)editorEntry=taskSet.find(e=>e.draft)||null;
  activateTask(taskSet[Math.min(at,taskSet.length-1)]);
};
$("addTask").onclick=()=>{
  if(!roomFor(1))return;
  activeEntry=taskEntry(config());
  taskSet.push(activeEntry);
  renderTaskSet();
  msg(L("Added task ","已加入第 ")+taskSet.length+L(" to the set."," 题。"));
};
$("addSplit").onclick=()=>{
  const entries=spec.sections[split].map((row,task_id)=>taskEntry(row.draft||{
    kind:"registered",version:settings.version,suite:spec.name,split,task_id,
    variant:row.variant,episode_id:row.variants[row.variant].episode_id
  }));
  if(!roomFor(entries.length-(freshStart()?1:0)))return;
  if(freshStart()){taskSet=[]; editorEntry=null;}
  taskSet.push(...entries);
  activateTask(entries[0]);
  msg(L("Added "+entries.length+" tasks.","已加入 "+entries.length+" 题。"));
};
$("operation").onchange=e=>change(d=>setOperation(d,e.target.value));
function identity(d){
  if(isScene(d))return JSON.stringify([d.suite,d.colors,d.shapes,d.tones,d.positions_mm,d.steps,d.wording]);
  return JSON.stringify([d.colors,d.positions_mm,d.sizes_mm,d.seed,d.jitter_mm,d.target,d.operation||"hold"]);
}
// Only positions and, for cubes, the two randomization settings can change.
// Revalidate each destination against the proposed layout before enabling it.
function alignedDraft(entry){
  if(!editing||entry===editorEntry||!entry.draft)return null;
  const d=entry.draft;
  if(editableName(d)!==editableName(draft))return null;
  for(const k of ["colors","shapes","tones","sizes_mm"])
    if(JSON.stringify(d[k])!==JSON.stringify(draft[k]))return null;
  const next=copy(d);
  next.positions_mm=copy(draft.positions_mm);
  if(!isScene(d)){next.seed=draft.seed;next.jitter_mm=draft.jitter_mm;}
  if(identity(next)===identity(d))return null;
  try{validate(next);}catch(e){if(e instanceof TypeError)throw e;return null;}
  return next;
}
function canBatch(entry,mode){
  if(mode==="remove")return true;
  if(mode==="editable")return !!entry.ref;
  if(mode==="restore")return !!entry.link;
  if(mode==="align")return !!alignedDraft(entry);
  return !!entry.draft&&(!isScene(entry.draft)||mode==="targets");
}
// Preserve explicit duplicates and order. Only new combinations are deduplicated.
function batchPlan(entries,mode){
  const existing=new Set(taskSet.filter(e=>e.draft).map(e=>identity(e.draft)));
  const insert=new Map(), replace=new Map();
  let count=0;
  for(const entry of entries){
    if(mode==="align"){
      const row=alignedDraft(entry);
      if(row)replace.set(entry,row);
      continue;
    }
    const d=entry.draft;
    if(!canBatch(entry,mode))continue;
    if(isScene(d)){
      const more=[];
      for(let i=0;i<d.colors.length;i++){
        const row=tryScene(d,c=>swapStep(c,0,0,i));
        if(!row||existing.has(identity(row)))continue;
        more.push(row);existing.add(identity(row));
      }
      if(more.length)insert.set(entry,more);
      count+=more.length;
      continue;
    }
    if(Object.hasOwn(operations,mode)){
      if((d.operation||"hold")!==mode){
        const row=copy(d);
        setOperation(row,mode);
        replace.set(entry,row);
      }
      continue;
    }
    const targets=mode==="actions"?[d.target]:d.colors.filter(c=>d.colors.indexOf(c)===d.colors.lastIndexOf(c));
    const actions=mode==="targets"?[d.operation||"hold"]:Object.keys(operations);
    const more=[];
    for(const target of targets)for(const op of actions){
      const row={...d,target};setOperation(row,op);
      const key=identity(row);
      if(existing.has(key))continue;
      more.push(row);existing.add(key);
    }
    if(more.length)insert.set(entry,more);
    count+=more.length;
  }
  return {insert,replace,count};
}
function commitPlan(plan){
  if(!roomFor(plan.count))return;
  const result=[];
  for(const entry of taskSet){
    result.push(entry);
    for(const d of plan.insert.get(entry)||[])result.push(taskEntry(d));
  }
  for(const [entry,next] of plan.replace){
    rememberEntry(entry,entry.draft,entry.selected);
    entry.draft=next;
  }
  taskSet=result;
  if(editing)activateTask(editorEntry);
  else renderTaskSet();
  msg(plan.count?L("Added "+plan.count+" tasks with matching starts.","已追加 "+plan.count+" 道相同初态的任务。"):
    L("Updated "+plan.replace.size+" tasks.","已更新 "+plan.replace.size+" 道任务。"));
}
$("expandActions").onclick=()=>commitPlan(batchPlan([editorEntry],"actions"));
function checkedEntries(){
  return Array.from($("taskRows").querySelectorAll("input:checked"),el=>taskSet[Number(el.value)]);
}
function describeBatch(){
  const mode=$("batchOperation").value;
  const remove=mode==="remove";
  for(const box of $("taskRows").querySelectorAll("input")){
    box.disabled=!canBatch(taskSet[Number(box.value)],mode);
    if(box.disabled)box.checked=false;
  }
  const checked=checkedEntries();
  const count=taskSet.filter(e=>canBatch(e,mode)).length;
  const all=$("selectAll");
  all.checked=count>0&&count===checked.length;
  all.indeterminate=checked.length>0&&checked.length<count;
  all.disabled=!count;
  text("selectionCount",checked.length+" / "+count);
  if(mode==="editable"||mode==="restore"||mode==="align"){
    const n=checked.length;
    $("applyBatch").disabled=!n;
    $("batchSummary").classList.remove("warn");
    let note;
    if(mode==="editable")note=L("Edit "+n+" in place · keep links for this session","原位编辑 "+n+" 题 · 本次会话可恢复引用");
    if(mode==="restore")note=L("Restore "+n+" original links","恢复 "+n+" 道题的原始引用");
    if(mode==="align")note=count?L("Apply layout to "+n+" · keep each prompt","将当前布局同步至 "+n+" 题 · 保留各题指令"):
      L("Choose a scene with the same objects in a different layout.","请选择物体一致、位置不同的可编辑场景。");
    text("batchSummary",note);
    return;
  }
  if(remove){
    $("applyBatch").disabled=!checked.length;
    $("batchSummary").classList.toggle("warn",!!checked.length);
    text("batchSummary",L("Remove "+checked.length+" tasks","移除 "+checked.length+" 题"));
    return;
  }
  const plan=batchPlan(checked,mode);
  const total=taskSet.length+plan.count, over=total>maxTasks;
  $("applyBatch").disabled=over||!(plan.count||plan.replace.size);
  $("batchSummary").classList.toggle("warn",over);
  let note;
  if(over)note=L(total+" tasks exceed the limit of 256. Select fewer scenes.",total+" 题超过上限 256，请减少所选场景。");
  else if(!count)note=taskSet.some(e=>e.draft)?L("Use Rotate targets to vary the first step.","选择轮换抓取目标可改变首步物体。"):L("Registered references keep their original IDs.","注册引用保留原始编号。");
  else if(!checked.length)note=L("Select editable scenes to get started.","选择要编辑的场景。");
  else if(Object.hasOwn(operations,mode))note=L("Change "+plan.replace.size+" tasks · "+total+" total","修改 "+plan.replace.size+" 题 · 共 "+total+" 题");
  else note=L("Add "+plan.count+" tasks · "+total+" total","新增 "+plan.count+" 题 · 共 "+total+" 题");
  text("batchSummary",note);
}
function renderManager(){
  const rows=$("taskRows");
  rows.replaceChildren(...taskSet.map((entry,i)=>{
    const name=entryLabel(entry,i);
    const line=document.createElement("div");
    line.className="taskLine";
    line.classList.toggle("current",entry===activeEntry);
    const select=document.createElement("input");
    select.type="checkbox";select.value=String(i);
    select.checked=entry===activeEntry||($("batchOperation").value==="editable"&&!!entry.ref);
    select.setAttribute("aria-label",name);
    const go=button(name,()=>{$("taskManager").close();activateTask(entry);},null,"minimal openTask");
    go.dataset.index=i;
    const scene=document.createElement("span");
    scene.className="sceneSwatches";
    const note=document.createElement("span");
    if(entry.draft){
      const d=entry.draft;
      scene.append(...d.colors.map(c=>dot(c)));
      scene.title=d.colors.map(colorLabel).join(" · ");
      note.textContent=isScene(d)?d.steps.length+L(d.steps.length===1?" step":" steps"," 步"):L("Seed ","种子 ")+d.seed;
      go.title=isScene(d)?sceneLanguage(d):operations[d.operation||"hold"](d.target);
    }else{
      note.textContent=L("Linked","注册引用");go.title=entry.ref.episode_id;
    }
    line.append(select,go,scene,note);
    return line;
  }));
  describeBatch();
}
$("manageSet").onclick=()=>{
  const mode=$("batchOperation");
  const linked=taskSet.some(e=>e.ref);
  mode.querySelector('[value="editable"]').disabled=!linked;
  mode.querySelector('[value="restore"]').disabled=!taskSet.some(e=>e.link);
  mode.querySelector('[value="align"]').disabled=!editing||!taskSet.some(e=>alignedDraft(e));
  mode.value=linked&&(!editing||activeEntry?.ref)?"editable":editing&&isScene(draft)?"targets":"actions";
  renderManager();
  $("taskManager").showModal();
  const row=$("taskRows").querySelector(".current");
  $("taskRows").scrollTop=row?row.offsetTop:0;
};
$("taskRows").onchange=describeBatch;
$("batchOperation").onchange=describeBatch;
$("selectAll").onchange=e=>{
  for(const box of $("taskRows").querySelectorAll("input:enabled"))box.checked=e.target.checked;
  describeBatch();
};
function convertSelection(restore){
  const selected=checkedEntries();
  if(!selected.length)return;
  if(restore&&selected.some(e=>identity(e.draft)!==identity(e.original))&&
    !window.confirm(L("Restore the original links and discard changes to the selected copies?","恢复原始引用并放弃所选副本的编辑？")))return;
  // Construct every new entry before updating the set to keep the operation atomic.
  const next=new Map();
  try{
    for(const entry of selected){
      const ref=restore?entry.link:entry.ref;
      const row=taskEntry(restore?ref:fromReference(ref));
      if(!restore){row.link=copy(ref);row.source=ref.episode_id;}
      next.set(entry,row);
    }
  }catch(e){
    $("batchSummary").classList.add("warn");
    text("batchSummary",L("Check the selection. ","请核对所选任务。")+e.message);
    return;
  }
  const current=next.get(activeEntry)||next.get(selected[0]);
  taskSet=taskSet.map(e=>next.get(e)||e);
  if(next.has(editorEntry))editorEntry=taskSet.find(e=>e.draft)||null;
  $("taskManager").close();
  activateTask(current);
  msg(restore?L("Original links restored.","已恢复原始引用。"):L("Editable copies ready. Export the set to save your edits.","已转为可编辑副本。导出整套即可保存更改。"));
}
$("applyBatch").onclick=()=>{
  const mode=$("batchOperation").value;
  if(mode==="editable"||mode==="restore"){convertSelection(mode==="restore");return;}
  if($("batchOperation").value==="remove"){
    const removed=new Set(checkedEntries());
    if(!removed.size||!window.confirm(L("Remove "+removed.size+" tasks from the list?","从清单移除 "+removed.size+" 题？")))return;
    $("taskManager").close();
    const at=taskSet.indexOf(activeEntry);
    taskSet=taskSet.filter(e=>!removed.has(e));
    if(removed.has(editorEntry))editorEntry=taskSet.find(e=>e.draft)||null;
    if(!taskSet.length){
      begin(suites[0].sections.test[0].draft);
      starter=editorEntry;
    }else if(removed.has(activeEntry))activateTask(taskSet[Math.min(at,taskSet.length-1)]);
    else if(editing)paint();
    else renderTaskSet();
    $("batchOperation").value="actions";
    return;
  }
  const plan=batchPlan(checkedEntries(),$("batchOperation").value);
  if(taskSet.length+plan.count>maxTasks)return;
  $("taskManager").close();
  commitPlan(plan);
};
$("closeManager").onclick=()=>$("taskManager").close();
$("downloadSet").onclick=()=>$("saveSet").click();
