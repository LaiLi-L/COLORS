"""Offline episode viewers. Embed only run metadata and relative asset links."""

from pathlib import Path
from html import escape
import json

STYLE = """
:root{--ink:#18292d;--muted:#536467;--green:#006752;--line:#d8dedc;--paper:#f4f5f1}
*{box-sizing:border-box}
body{margin:0 auto;max-width:1170px;color:var(--ink);font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif;
padding:24px clamp(14px,4vw,56px) 54px;background:var(--paper)}
a{color:var(--green);text-underline-offset:3px}
nav,.row{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
nav{padding:4px 0 18px;border-bottom:1px solid var(--line);margin-bottom:30px}
nav b{font-size:19px;letter-spacing:1px;display:flex;gap:10px;align-items:center}
nav b:before{content:"";width:38px;height:16px;background:linear-gradient(90deg,#cd5847 0 25%,#e6b049 25% 50%,#58a783 50% 75%,#486398 75%);border-radius:3px}
small,.sub{color:var(--muted);font-size:13px}
h1,h2,h3{line-height:1.25;letter-spacing:-.035em}
h1{font-size:clamp(25px,3.1vw,37px);margin:12px 0}
h2{margin:28px 0 12px;font-size:23px}
p{margin:8px 0 14px}h3{margin:8px 0 12px;font-size:18px}
.stage{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(260px,1fr);gap:20px;align-items:start}
.frame{background:#1c282a;border-radius:12px;overflow:hidden;color:white}
video,.frame img{display:block;width:100%;aspect-ratio:3/2;object-fit:contain}
.frame .sub{padding:10px 14px;color:#dbe6e3;display:flex;justify-content:space-between;align-items:center}
.panel{padding:18px;background:white;border:1px solid var(--line);border-radius:12px;min-width:0}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}
button{font:inherit;cursor:pointer;color:inherit;border:1px solid var(--line);background:white;border-radius:7px;padding:8px 14px}
button[aria-pressed=true]{background:var(--ink);color:#fff}
button:hover{border-color:var(--green)}
.event{display:grid;align-items:center;grid-template-columns:4.2em 1fr auto;width:100%;text-align:left;padding:8px 6px;border:0;border-bottom:1px solid var(--line);border-radius:0;font-size:14px}
.event:hover,.event.active{background:#e4f2e9;color:var(--green)}
time,code,.num{font-family:ui-monospace,Consolas,monospace;font-variant-numeric:tabular-nums}
.events{max-height:300px;overflow:auto}
.good{color:var(--green)}.bad{color:#983d2d}
.badge{padding:3px 8px;border-radius:5px;background:#e0eee5;font-size:13px;color:var(--green)}
.insight{border-left:3px solid #319979;padding-left:15px;margin:20px 0}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}
.metrics .num{font-size:clamp(20px,2.4vw,31px);display:block;margin:4px 0}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left;white-space:nowrap}
th,td{padding:11px 10px;border-bottom:1px solid var(--line);font-size:14px}
th{background:#e8eeeb}details{margin:14px 0}summary{cursor:pointer;font-weight:600}
footer{margin:30px 0 0;padding-top:16px;border-top:1px solid var(--line)}
@media(max-width:760px){.stage{grid-template-columns:minmax(0,1fr)}.metrics{grid-template-columns:1fr 1fr}.panel{padding:13px}
nav{margin-bottom:18px}.tabs button{font-size:14px;padding:7px 11px}.events{max-height:240px}}
"""


def page(title, body):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>COLORS · {escape(title)}</title>
<style>{STYLE}</style></head><body><nav><b>COLORS</b><small>BENCHMARK　/　{escape(title)}</small></nav>
{body}</body></html>"""


PLAYER = """
<div class="tabs" id="tabs" aria-label="题目"></div>
<div class="stage"><div>
<div class="frame"><video id="player" controls muted playsinline preload="metadata"></video><img id="still" alt="仿真关键帧" style="display:none">
<div class="sub"><span id="duration"></span><span>MuJoCo　/　Panda　/　20 Hz</span></div></div>
<div class="insight"><b id="title"></b><p id="instruction" lang="en"></p></div></div>
<div class="panel"><div class="row"><h3>事件回放</h3><span class="badge" id="outcome"></span></div>
<p class="sub">点击事件可直接定位到对应画面。</p>
<div class="events" id="events"></div>
<details><summary>查看判定依据</summary><p id="answer"></p><div id="steps"></div></details>
<a id="raw">逐帧验证记录</a></div></div>
<script>
const records=DATASET_HERE;
const by=id=>document.getElementById(id);
const video=by("player"),still=by("still");
let current=0;
function show(index){
 current=index;const r=records[index],v=r.result.verdict;
 video.pause();
 for(const [i,b] of Array.from(by("tabs").children).entries())b.setAttribute("aria-pressed",String(i===index));
 by("title").textContent=r.title;by("instruction").textContent=r.language;
 by("duration").textContent=r.result.actions+" 个控制步 · "+(r.result.actions/20).toFixed(2)+" 秒";
 by("outcome").textContent=v.strict?"严格通过":"未通过";
 by("outcome").style.cssText=v.strict?"":"background:#f9e4da;color:#933e29";
 by("answer").textContent="首次稳定抓起 "+(v.first||"无")+"。终态 "+(v.final?"通过":"失败")+"，过程 "+(v.process?"通过":"失败")+"。";
 by("steps").replaceChildren();
 for(const s of r.steps){const p=document.createElement("p");p.textContent=s.join("  →  ");by("steps").append(p)}
 by("raw").href=r.path+"/verified.json";
 if(r.video){video.src=r.path+"/replay.mp4";video.poster=r.path+"/start.jpg";video.style.display="block";still.style.display="none"}
 else{video.removeAttribute("src");video.style.display="none";still.src=r.path+"/start.jpg";still.style.display="block"}
 by("events").replaceChildren();
 const names={contact:"接触",lift:"稳定抓起",release:"松爪",stable_place:"稳定放置"};
 for(const e of v.events){
   const b=document.createElement("button");b.className="event";b.dataset.seconds=e.t;
   for(const [tag,s] of [["time",e.t.toFixed(2)+" s"],["span",names[e.event]||e.event],["code",e.object]]){
      const x=document.createElement(tag);x.textContent=s;b.append(x)}
   b.onclick=()=>{if(r.video){video.pause();video.currentTime=e.t}else{still.src=r.path+"/frame-"+e.frame+".jpg"}
                 highlight(e.t)};by("events").append(b)
 }
 highlight(0)
}
function highlight(t){const buttons=Array.from(by("events").children);const active=buttons.filter(b=>Number(b.dataset.seconds)<=t+.003).pop();
 for(const b of buttons)b.classList.toggle("active",b===active)}
video.addEventListener("timeupdate",()=>highlight(video.currentTime));
records.forEach((r,i)=>{const b=document.createElement("button");b.textContent=r.label;b.onclick=()=>show(i);by("tabs").append(b)});
show(0);
</script>"""


def player(base, tasks, relative="", extras=()):
    from PIL import Image
    import numpy as np

    records = []
    entries = [(task, base, relative) for task in tasks] + list(extras)
    for i, (task, folder, prefix) in enumerate(entries):
        path = Path(folder) / task.episode_id
        verified = json.loads((path / "verified.json").read_text())
        video = (path / "replay.mp4").is_file()
        if (path / "rgb.npy").is_file():
            frames = np.load(path / "rgb.npy", mmap_mode="r")
            Image.fromarray(frames[0]).save(path / "start.jpg", quality=94)
            if not video:
                for event in verified["verdict"]["events"]:
                    k = event["frame"]
                    Image.fromarray(frames[k]).save(path / f"frame-{k}.jpg", quality=94)
        elif not (path / "start.jpg").is_file():
            raise ValueError("Replay has no preview")
        label, title = {
            "original": (
                "01　深红方块",
                "选深红方块放在中央标记左边，再把红柱叠在它上面。",
            ),
            "color-swap": (
                "02　交换颜色",
                "两块方块交换颜色。指令不变，首次抓取的物体应改变。",
            ),
            "right": (
                "03　改变方位",
                "只把左边改成右边。抓取对象保持不变，落点应改变。",
            ),
        }.get(
            getattr(task, "variant", None)
            if task.family.startswith("twins-")
            else None,
            (f"任务 {i + 1}", "物理回放"),
        )
        if task.family.startswith("compass-"):
            label, title = "空间 · " + task.cell[2], "同一初态，按指定关系放置。"
        if task.family.startswith("cubes-"):
            prefix = "换色" if task.group == "diagnostic" else "Easy"
            label, title = prefix + " · " + task.target_color, task.language_zh
        if hasattr(task, "order"):
            if isinstance(task.order, str):
                label, title = (
                    "顺序 · " + task.order,
                    "四个独立步骤，按完整指令逐一完成。",
                )
            else:
                label, title = (
                    f"程序 {i + 1}",
                    "按初态绑定对象，逐项检查目标和先后约束。",
                )
        if task.family.startswith("towers-"):
            label, title = (
                "双塔 · " + task.cell[0],
                "两座塔互不依赖，按照本题指定的顺序完成。",
            )
        if "geometry" in verified and not task.family.startswith("cubes-"):
            label = verified["policy"] + " · " + task.cell[2]
            title = "原动作重放 · " + (verified["verdict"]["failure"] or "严格通过")
        records.append(
            dict(
                label=label,
                title=title,
                result=verified,
                language=task.language,
                steps=task.steps,
                video=video,
                path=prefix + task.episode_id,
            )
        )
    data = json.dumps(records, ensure_ascii=False).replace("<", r"\u003c")
    return PLAYER.replace("DATASET_HERE", data)


def write_viewer(
    base,
    tasks,
    description="脚本专家使用特权状态。裁判根据接触、抬升、松爪和稳定时长独立判分。",
):
    base = Path(base)
    body = f"<h1>任务与物理回放</h1><p>{escape(description)}</p>"
    html = page("物理回放", body + player(base, tasks))
    (base / "index.html").write_text(html, encoding="utf8")
    print((base / "index.html").resolve())
