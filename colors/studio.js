"use strict";
const $ = id => document.getElementById(id);
const live = !!BOOT.token;
const pool = BOOT.library?.items || [];
const failedClips=new Set();
const playable=item=>item.video&&!failedClips.has(item.episode_id);
const hues={red:"红色",orange:"橙色",yellow:"黄色",green:"绿色",blue:"蓝色",purple:"紫色",neutral:"灰色"};
const shapes={cube:"方块",cuboid:"长方体",sphere:"球",cylinder:"圆柱",triangular_prism:"三棱柱"};
const planar={left:"左侧",right:"右侧",front:"前方",behind:"后方",front_left:"左前方",front_right:"右前方",back_left:"左后方",back_right:"右后方"};
const goals={...planar,on:"高台上",inside:"槽内",hold:"抓起并保持"};
const factors={
  shape:["同形物体","球体干扰","三棱柱干扰","圆柱干扰","长方体干扰"],
  space:["不限制起点","距边界 13°","距边界 10°","距边界 6°","距边界 3°"],
  operation:["抓起保持","平面放置","放到高台","放入槽中","叠放到物体上"],
  sequence:["单步","两步任意顺序","两步顺序","三步顺序","四步顺序"]
};
const axisName={color:"颜色",shape:"形状",space:"方位",operation:"操作",sequence:"顺序"};
const events={contact:"首次接触",lift:"稳定抓起",release:"松开",stable_place:"稳定放置"};
const failures={no_selection:"未稳定抓起",precedence:"先后关系错误",structure_lost:"终态结构丢失",wrong_object:"选错物体",no_release:"未松爪",missing_goal:"目标未完成"};
const letters={below_floor:"色差低于 3",shade_ambiguous:"深浅歧义",occluded:"存在遮挡",few_pixels:"有效像素不足",invisible:"目标不可见"};
let list=pool.slice(), position=0, current=null, order=[], chosen=null, revealed=false;
let mode="scene", taskURL="", waiting=false, running=0, sequenceToken=0, showLabels=false;
const put=(id,text)=>{$(id).textContent=text;};
function fillSelect(id,pairs) {
  const sel=$(id);
  sel.replaceChildren(new Option(live?"随机":"全部",""));
  for (const [k,label] of Object.entries(pairs)) sel.add(new Option(label,k));
}
function setup(){
  put("mode",live?"本机运行":"离线题库");
  put("filter-title",live?"生成任务":"筛选任务");
  put("generate",live?"生成任务":"随机换一题");
  put("jump-filters",live?"出题":"筛选");
  put("guide-mode",live?"固定种子和条件即可重现同一题。生成后先查看初态，点击运行示教再执行动作并核对回放。":"在已录制的任务中筛选条件，查看测量结果和回放。要实时出题，请在项目环境运行 colors-bench studio --open。");
  $("variants").hidden=!live;
  for(const b of $("variants").querySelectorAll("button"))b.onclick=()=>sameScene(Number(b.dataset.mix));
  for(const [k,vals] of Object.entries(factors)) fillSelect(k,Object.fromEntries(vals.map((a,i)=>[i+1,(i+1)+" · "+a])));
  fillSelect("hue",Object.fromEntries(Object.entries(hues).filter(([c])=>c!=="neutral")));
  fillSelect("goal",goals);
  for(const id of ["free-label","slider","seed-row"]) $(id).hidden=!live;
  $("band").hidden=live;
  $("color").disabled=$("free").checked;
  $("jump-filters").onclick=()=>document.querySelector(".filters").scrollIntoView({block:"start"});
  $("how").onclick=()=>$("guide").showModal();
  $("close").onclick=()=>$("guide").close();
  $("free").onchange=()=>{$("color").disabled=$("free").checked;};
  $("color").oninput=()=>put("color-readout",Number($("color").value).toFixed(2));
  $("reroll").onclick=()=>{ $("seed").value=crypto.getRandomValues(new Uint32Array(1))[0] % 2147483648; };
  $("prev").onclick=()=>navigate(-1);
  $("next").onclick=()=>navigate(1);
  $("reset").onclick=reset;
  $("clear-empty").onclick=reset;
  $("generate").onclick=()=>{
    if(live) return generate();
    if(list.length>1) navigate(1+Math.floor(Math.random()*(list.length-1)));
    document.querySelector(".workspace").scrollIntoView({block:"start"});
  };
  $("play").onclick=async()=>{
    if(!current.verdict) await runLive();
    else if(playable(current)) videoAt(0);
    else if(current.verdict.events.length) jump(current.verdict.events[0],0);
    else display("last");
  };
  for(const id of ["scene","input","last"]) $(id).onclick=()=>display(id);
  $("reveal").onclick=()=>{revealed=!revealed;chosen=null;feedback();};
  $("copy").onclick=copyCommand;
  $("video").ontimeupdate=()=>{
    const clip=$("video");
    if(mode!=="film" || !current.verdict) return;
    const items=current.verdict.events;
    let active=-1;
    items.forEach((e,i)=>{if(clip.currentTime+0.02>=e.frame/20)active=i;});
    [...$("events").children].forEach((b,i)=>b.classList.toggle("on",active===i));
  };
  document.addEventListener("keydown",e=>{
    if(waiting||$("guide").open||e.ctrlKey||e.altKey||e.metaKey||["INPUT","SELECT","VIDEO","TEXTAREA"].includes(e.target.tagName))return;
    if(e.key==="ArrowLeft" || e.key==="ArrowRight"){e.preventDefault();navigate(e.key==="ArrowRight"?1:-1);}
    else if(current&&/^[1-4]$/.test(e.key)) choose(order[Number(e.key)-1]);
  });
  if(!live) {
    document.querySelectorAll(".filters input,.filters select").forEach(x=>x.addEventListener("change",filter));
    filter();
  } else generate();
}
function error(msg=""){
  $("alert").hidden=!msg;put("alert",msg);
}
function constraints(){
  const lo=$("lower").valueAsNumber,hi=$("upper").valueAsNumber;
  if(!Number.isFinite(lo)||!Number.isFinite(hi)||lo<5||hi>25||lo>hi) throw Error("总难度须在 5 到 25 之间，下限不能高于上限。");
  const request={total:[lo,hi]};
  for(const k in factors)if($(k).value)request[k]=Number($(k).value);
  for(const k of ["goal","hue"])if($(k).value)request[k]=$(k).value;
  if(live){
    request.seed=$("seed").valueAsNumber;
    if(!Number.isInteger(request.seed)||request.seed<0||request.seed>2147483647)throw Error("种子需为 0 到 2147483647 的整数。");
    if(!$("free").checked)request.color=Number($("color").value);
  }
  return request;
}
function reset(){
  for(const k of [...Object.keys(factors),"hue","goal","band"])$(k).value="";
  $("lower").value=5;$("upper").value=25;$("color").value=.5;$("color").disabled=true;
  $("free").checked=true;$("seed").value=43;put("color-readout","0.50");error();
  if(!live)filter();else generate();
}
function filter(){
  error();
  try{
    const q=constraints(),bin=$("band").value;
    list=pool.filter(s=> s.total>=q.total[0]&&s.total<=q.total[1]&&
      Object.keys(factors).every(k=>!q[k]||q[k]===s.axes[k])&&
      (bin===""||Number(bin)===Math.min(2,Math.floor(s.axes.color*3)))&&
      (!q.hue||q.hue===s.nodes[0].selector.color)&&(!q.goal||q.goal===s.nodes[0].goal.kind));
  }catch(e){error(e.message);list=[];}
  put("count","符合条件 "+list.length+" / "+pool.length+" 题");
  position=0;
  show();
}
function navigate(step){
  if(waiting||!list.length)return;
  if(live && (position+step<0||position+step>=list.length))return;
  position=(position+step+list.length)%list.length;
  error();
  show();
}
function object(sel){
  return hues[sel.color]+shapes[sel.shape];
}
function instruction(node,task){
  const sel=node.selector,kind=node.goal.kind;
  const source=sel.source_relation?"初始位于中央标记"+planar[sel.source_relation.kind]+"的":"";
  const prefix=sel.shade?"从"+source+"两块"+object(sel)+"中，":"";
  const who=sel.shade?"较"+(sel.shade==="darker"?"深":"浅")+"的一块":source+object(sel);
  if(kind==="hold")return prefix+"抓起"+who+"并保持悬空";
  let dest="放在中央标记"+planar[kind];
  if(kind==="on")dest=task.bindings[node.goal.anchor]?"叠在第 "+(task.order.indexOf(node.goal.anchor)+1)+" 步放好的方块上":"放在左侧灰色高台上";
  if(kind==="inside")dest="放进右侧的开口槽";
  return prefix+"把"+who+dest;
}
function syncInputs(s){
  const q=s.request;
  for(const k of [...Object.keys(factors),"hue","goal"])$(k).value=q[k]??"";
  $("seed").value=q.seed;$("lower").value=q.total[0];$("upper").value=q.total[1];
  $("free").checked=q.color==null;$("color").value=q.color??0.5;
  $("color").disabled=waiting||$("free").checked;
  put("color-readout",Number($("color").value).toFixed(2));
  put("count",s.available+" 种可选离散组合。固定种子可复现。");
  for(const b of $("variants").querySelectorAll("button"))b.setAttribute("aria-pressed",String(Number(b.dataset.mix)===s.axes.color));
}
function show(){
  sequenceToken++;
  $("video").onerror=null;
  $("video").pause();$("video").removeAttribute("src");$("video").load();
  current=list[position]||null;
  $("task").hidden=!current;$("empty").hidden=!!current||live;
  $("type").hidden=!current;
  $("prev").disabled=waiting||list.length<=1||(live&&position===0);
  $("next").disabled=waiting||list.length<=1||(live&&position===list.length-1);
  $("generate").disabled=waiting||(!live&&list.length<=1);
  if(!current){put("qid","未选择任务");return;}
  const s=current;
  if(live)syncInputs(s);
  chosen=null;revealed=false;showLabels=false;
  order=s.inventory.map(o=>o.name).sort((a,b)=>center(a)[0]-center(b)[0]||a.localeCompare(b));
  put("qid",(live?"生成记录 ":"任务 ")+String(position+1).padStart(2,"0")+" / "+list.length);
  put("type",factors.sequence[s.axes.sequence-1]);
  const lines=s.order.map(id=>instruction(s.nodes.find(n=>n.id===id),s));
  put("heading",lines.length===1?lines[0]:(s.before.length?"按顺序完成以下 "+lines.length+" 步":"以下两步可以交换顺序"));
  $("steps").hidden=lines.length===1;
  $("steps").replaceChildren(...lines.map(t=>{const li=document.createElement("li");li.textContent=t;return li;}));
  put("prompt",s.language);
  $("english").open=false;
  put("total",s.total.toFixed(2));
  $("levels").replaceChildren();
  for(const [k,title] of Object.entries(axisName)){
    const row=document.createElement("div");row.className="level";
    const label=document.createElement("span");label.textContent=title;
    const track=document.createElement("div");track.className="track";
    const bar=document.createElement("i");bar.style.width=(100*(k==="color"?s.axes[k]:s.axes[k]/5))+"%";
    track.append(bar);
    const value=document.createElement("b");value.textContent=k==="color"?s.axes[k].toFixed(2):s.axes[k];
    row.title=k==="color"?"颜色近邻参数，数值越高越接近目标":factors[k][s.axes[k]-1];
    row.append(label,track,value);$("levels").append(row);
  }
  const m=s.measure;
  put("de",m.delta_e76?.toFixed(2)??"—");put("dl",m.delta_l?.toFixed(2)??"—");
  put("margin",m.boundary_deg==null?"—":m.boundary_deg.toFixed(1)+"°");
  put("photo-status",m.issues.length?"诊断样本 · "+m.issues.map(x=>letters[x]||x).join("、"):"✓ 通过清晰度与深浅检查");
  $("photo-status").className=m.issues.length?"wrong":"correct";
  put("duration",s.seconds+" 秒");
  put("foot","种子 "+s.source_seed+"　·　序号 "+s.index+"　·　Panda / 20 Hz");
  if(taskURL)URL.revokeObjectURL(taskURL);
  taskURL=URL.createObjectURL(new Blob([JSON.stringify(s.program,null,2)],{type:"application/json"}));
  $("download").href=taskURL;$("download").download=s.episode_id+".json";
  $("last").disabled=!s.verdict;
  put("play",!s.verdict?"▶　运行示教":playable(s)?"▶　示教回放":"查看关键帧");
  $("events").replaceChildren();
  put("verdict",s.verdict?"点击回放查看实际抓放与判定。":"初始场景已渲染。运行示教后显示接触和放置事件。");
  $("verdict").className="muted";
  if(s.verdict) {
    const start=document.createElement("button");
    start.textContent="展开 "+s.verdict.events.length+" 个事件 →";
    start.onclick=timeline;$("events").append(start);
  }
  $("choices").replaceChildren(...order.map((name,i)=>choiceButton(name,i,false)));
  display("scene");feedback();
}
function center(name){return current.measure.centroids_px[name]||[112,112];}
function asset(file){return "assets/"+current.episode_id+"/"+file;}
function choiceButton(name,i,overlay){
  const b=document.createElement("button");
  b.type="button";b.dataset.id=name;
  b.setAttribute("aria-label","选择第 "+(i+1)+" 个物体");
  if(overlay){
    const [cx,cy]=center(name);
    const isInput=mode==="input";
    b.style.left=(100*(isInput?(1/6+(cx+.5)/336):(cx+.5)/224))+"%";
    b.style.top=(100*(isInput?(cy+.5)/224:(cy+.5-37)/149))+"%";
    b.style.width=isInput?"5.8%":"8.6%";
    const label=document.createElement("span");label.textContent=i+1;b.append(label);
  }else b.textContent=i+1;
  b.onclick=()=>choose(name);
  b.onmouseenter=()=>highlight(name);
  b.onmouseleave=()=>highlight(null);
  b.onfocus=()=>highlight(name);b.onblur=()=>highlight(null);
  return b;
}
function highlight(name){
  document.querySelectorAll("button[data-id]").forEach(b=>b.classList.toggle("active",b.dataset.id===name));
}
function choose(name){
  if(!current||!order.includes(name))return;
  if(!["scene","input"].includes(mode))display("scene");
  chosen=name;revealed=false;feedback();
}
function feedback(){
  const valid=current.allowed_first;
  const correct=valid.includes(chosen);
  for(const b of document.querySelectorAll("button[data-id]")){
    const good=valid.includes(b.dataset.id);
    b.classList.toggle("correct",good&&(revealed||b.dataset.id===chosen));
    b.classList.toggle("wrong",!good&&b.dataset.id===chosen);
    b.setAttribute("aria-pressed",String(b.dataset.id===chosen));
  }
  put("reveal",revealed?"隐藏答案":"查看答案");
  let msg="按画面从左到右编号。点击物体或按数字键 1–4。";
  if(revealed)msg="合法起手为 "+valid.map(n=>order.indexOf(n)+1).sort().join(" 或 ")+" 号。"+(valid.length>1?"任意顺序题接受多个起手。":"对象按最初的位置和外观绑定。");
  if(chosen){
    if(correct)msg="选对了。"+(valid.length>1?"这道题有两种合法起手。":"可以运行示教，查看夹爪如何完成任务。");
    else if(chosen===current.twin)msg="这个方块的深浅相同，再核对一下它相对中央标记的起始方位。";
    else if(chosen===current.foil)msg="这是两个候选中较浅的一块，再看一下上表面的亮度。";
    else msg="再核对物体的颜色和形状，留意第一步要抓哪一个。";
  }
  put("feedback",msg);
  $("feedback").className=revealed||correct?"correct":chosen?"wrong":"";
}

function timeline(){
  const v=current.verdict;
  if(!v)return;
  const pane=$("events");
  if(!showLabels){
    pane.replaceChildren(...v.events.map((e,i)=>{
      const b=document.createElement("button");
      const t=document.createElement("time");t.textContent=(e.frame/20).toFixed(2)+"s";
      const label=document.createElement("span");label.textContent=(events[e.event]||e.event)+" · "+(order.indexOf(e.object)+1)+" 号";
      b.append(t,label);b.onclick=()=>jump(e,i);
      return b;
    }));
  }
  showLabels=true;
  put("verdict",v.strict?"✓ 终态与过程均通过":"未通过 · "+(failures[v.failure]||v.failure||"检查事件"));
  $("verdict").className=v.strict?"correct":"wrong";
}
function display(view,frame=null){
  mode=view;
  const input=view==="input", player=$("video");
  if(view!=="film")player.pause();
  player.hidden=view!=="film";$("view").hidden=!player.hidden;
  $("display").classList.toggle("raw",input);
  const last=view==="last";
  if(last||view==="key")timeline();
  $("marks").replaceChildren();
  $("marks").hidden=!["input","scene"].includes(view);
  if(!$("marks").hidden)$("marks").replaceChildren(...order.map((name,i)=>choiceButton(name,i,true)));
  if(view!=="film"){
    const file=last?"frame-"+(current.seconds*20)+".jpg":view==="key"?"frame-"+frame+".jpg":input?"initial.png":"start.jpg";
    $("view").src=asset(file);
  }
  put("camera",input?"RGB 224 × 224":last?"终态":view==="scene"?"DESK 480 × 320":view==="film"?"物理重放":"第 "+frame+" 帧");
  for(const k of ["scene","input","last"])$(k).setAttribute("aria-pressed",String(k===view));
  for(const b of $("events").children)b.classList.remove("on");
  feedback();
}
function videoAt(time,autoplay=true){
  const v=$("video"), wanted=current.episode_id, token=sequenceToken;
  display("film");timeline();
  v.onerror=()=>{
    if(token!==sequenceToken||current?.episode_id!==wanted)return;
    failedClips.add(wanted);
    put("play","查看关键帧");
    if(mode!=="film")return;
    error("浏览器暂时无法播放此视频。已切换到事件关键帧。");
    const trace=current.verdict.events;
    if(!trace.length){display("last");return;}
    const nearest=trace.reduce((best,e)=>Math.abs(e.frame/20-time)<Math.abs(best.frame/20-time)?e:best);
    jump(nearest,trace.indexOf(nearest));
  };
  const apply=()=>{
    if(token!==sequenceToken||current?.episode_id!==wanted||mode!=="film")return;
    v.currentTime=time;
    if(autoplay)v.play().catch(()=>{});
    else v.pause();
  };
  if(v.getAttribute("src")!==asset("replay.mp4")){
    v.src=asset("replay.mp4");
    v.addEventListener("loadedmetadata",apply,{once:true});v.load();
  }else if(v.readyState>=1)apply();
  else v.addEventListener("loadedmetadata",apply,{once:true});
}
function jump(e,index){
  if(playable(current))videoAt(e.frame/20,false);
  else display("key",e.frame);
  [...$("events").children].forEach((b,i)=>b.classList.toggle("on",index===i));
}
function busy(text=""){
  waiting=!!text;$("busy").hidden=!text;put("work-status",text);
  for(const e of document.querySelectorAll(".filters button,.filters input,.filters select,#variants button"))e.disabled=waiting;
  $("play").disabled=waiting;
  $("prev").disabled=waiting||position===0;
  $("next").disabled=waiting||position>=list.length-1;
  $("color").disabled=waiting||$("free").checked;
}
async function request(kind,body){
  const headers={"Content-Type":"application/json","X-Colors-Token":BOOT.token};
  const r=await fetch("/api/"+kind,{method:"POST",headers,body:JSON.stringify(body)});
  const d=await r.json();
  if(!r.ok)throw Error(d.error||"无法创建任务");
  for(let i=0;i<3600;i++){
    await new Promise(resolve=>setTimeout(resolve,i<45?350:900));
    const next=await fetch("/jobs/"+d.job,{headers});
    if(next.status===202)continue;
    const item=await next.json();
    if(!next.ok)throw Error(item.error||"执行异常");
    item.request=body.request;return item;
  }
  throw Error("等待超时，请检查本机终端。");
}
function friendly(e){
  if(e.message.includes("No feasible task"))return "当前条件没有可行任务。抓起保持只能选单步，叠放需要至少两个有序步骤。请同时检查总分和目标区域。";
  if(e.message==="Failed to fetch")return "连接已中断。请检查本机 Studio 是否仍在运行。";
  return e.message;
}
function sameScene(color){
  if(!live||waiting||!current)return;
  const opts={...current.axes,color,seed:current.source_seed,total:[5,25],
              hue:current.nodes[0].selector.color,goal:current.nodes[0].goal.kind};
  return generate(opts,current);
}
async function generate(override=null,source=null){
  if(waiting)return;
  error();
  try{
    const req=override||constraints();
    busy("正在生成初始场景并测量可见度…");
    document.querySelector(".workspace").scrollIntoView({block:"start"});
    const item=await request("preview",{request:req,index:source?.index??0});
    if(source&&(source.family!==item.family||source.language!==item.language||source.foil!==item.foil||
           source.target!==item.target||source.inventory.some((a,j)=>{
             const b=item.inventory[j];
             return a.name!==b.name||a.shape!==b.shape||a.color!==b.color||
                    String(a.xy)!==String(b.xy)||(a.name!==source.foil&&String(a.rgb)!==String(b.rgb));
           })))throw Error("同题对照不一致，已停止切换。");
    const known=list.findIndex(x=>x.episode_id===item.episode_id);
    if(known===-1){list.push(item);position=list.length-1;}
    else {
      if(list[known].task_digest!==item.task_digest)throw Error("题号冲突，未复用已有数据。");
      list[known]={...list[known],request:req,available:item.available};position=known;
    }
    show();
  }catch(e){error(friendly(e));}
  finally{busy();}
}
async function runLive(){
  if(waiting||!current||!live)return;
  const id=current.episode_id,req=current.request;
  busy("正在执行 "+current.seconds*20+" 个控制周期并校验动作回放…");error();
  try{
    const item=await request("play",{request:req,index:current.index,episode_id:id});
    if(item.episode_id!==id)throw Error("任务已变化，请重新生成。");
    const previous=chosen;
    list[position]=item;show();chosen=previous;feedback();
    if(playable(item))videoAt(0);else display("last");
  }catch(e){error(friendly(e));}
  finally{busy();}
}
function command(item){
  const q=item.request||BOOT.library?.request||{seed:item.source_seed};
  const sections=["colors-bench generate","--index",String(item.index)];
  if(BOOT.library?.version)sections.push("--sampler",BOOT.library.version);
  for(const k of ["seed","color","shape","space","operation","sequence","total","hue","goal"]){
    const value=q[k];
    if(value==null)continue;
    const repr=Array.isArray(value)?value.join(".."):String(value);
    if(/^[a-z0-9._-]+$/.test(repr))sections.push("--"+k,repr);
  }
  return sections.join(" ");
}
async function copyCommand(){
  const text=command(current);
  try{
    await navigator.clipboard.writeText(text);
    put("copy","已复制 ✓");setTimeout(()=>put("copy","复制复现命令"),1800);
  }catch{
    const field=document.createElement("input");field.type="text";field.value=text;field.readOnly=true;
    $("alert").replaceChildren(field);$("alert").hidden=false;field.select();
  }
}
setup();

