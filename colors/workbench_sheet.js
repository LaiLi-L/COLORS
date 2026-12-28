// Millimetres throughout. The SVG tiles fit both A4 and US Letter at 100%.
// All dimensions, colors and centers come from the same kit as the CAD files.
function setupSheet(kit, chinese=false) {
  const L=(en,zh)=>chinese?zh:en;
  const esc=s=>String(s).replace(/[&<>"']/g,c=>({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  })[c]);
  const num=v=>Number(v.toFixed(3));
  const colors={red:"红",green:"绿",blue:"蓝",yellow:"黄",orange:"橙",purple:"紫"};
  const parts=kit.layout.map(([id,key,color,model,hex,x,y])=>{
    const item=kit.parts.find(p=>p.id===key);
    const shape=model.startsWith("cube-")?"cube":model;
    const name={cube:"cube",cuboid:"block",triangular_prism:"prism",cylinder:"cylinder",sphere:"sphere"};
    if(!item||!name[shape]||!/^#[0-9A-F]{6}$/.test(hex))throw new Error("Invalid scene part");
    return {id,shape,x,y,size:item.size_mm,hex,
      label:L(color[0].toUpperCase()+color.slice(1)+" "+name[shape],
        colors[color]+"色"+({cube:"方块",cuboid:"长方体",triangular_prism:"三棱柱",cylinder:"圆柱",sphere:"球体"})[shape])};
  });
  for(const m of kit.markers){
    const [x,y]=m.xy_mm;
    parts.push({id:m.name,shape:"fixture",x,y,size:m.size_mm,label:L(m.name,m.zh)});
  }
  // Fit four landscape sheets when possible. Choose cuts in the gaps
  // between objects, keeping a margin around each outermost footprint.
  function seam(axis,limit){
    const radius=p=>p.size[axis==="x"?0:1]/2;
    const lo=Math.ceil(Math.max(...parts.map(p=>p[axis]+radius(p)))+4-limit);
    const hi=Math.floor(Math.min(...parts.map(p=>p[axis]-radius(p)))-4+limit);
    let best=null,score=-Infinity;
    for(let i=lo;i<=hi;i++){
      const clearance=Math.min(12,Math.abs(i)-3,...parts.map(p=>Math.abs(i-p[axis])-radius(p)));
      const value=clearance-Math.abs(i)*.01;
      if(value>score){best=i;score=value;}
    }
    return best;
  }
  const sx=seam("x",246),sy=seam("y",156),wide=sx!==null&&sy!==null;
  const [cols,w,h,pw,ph,fy]=wide?[2,246,156,274,206,24]:[3,188,204,206,274,33];
  const fx=(pw-w)/2,right=fx+w;
  // The station tray reaches X = +288. The six-tile frame covers all
  // legal editor coordinates, including a block at the far left edge.
  const left=wide?sx-w:kit.markers.some(m=>m.xy_mm[0]>200)?-273:-282;
  const top=wide?sy+h:198;
  const pageSize='width:'+pw+'mm;height:'+ph+'mm;';
  const orientation=wide?"landscape":"portrait";
  function label(x,y,s,size=3,anchor="middle",weight=400,color="#283743"){
    return '<text x="'+x+'" y="'+y+'" font-size="'+size+'" text-anchor="'+anchor+
      '" font-weight="'+weight+'" fill="'+color+'">'+esc(s)+'</text>';
  }
  const path=(d,color="#364956",width=.24,extra="")=>
    '<path d="'+d+'" stroke="'+color+'" stroke-width="'+width+'" fill="none" '+extra+'/>';
  function rect(x,y,w,h,attributes){
    return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" '+attributes+'/>';
  }
  function footprint({id,shape,x,y,size:[dx,dy],hex,label:name}){
    const a=dx/2,b=dy/2;
    if(![x,y,dx,dy].every(Number.isFinite)||dx<=0||dy<=0||
      x-a<left||x+a>left+w*cols||y+b>top||y-b<top-h*2)throw new Error("Outside sheet");
    const fixture=shape==="fixture", color=hex||"#586676";
    const style='fill="white" stroke="#263b49" stroke-width=".4"';
    let edge=rect(-a,-b,dx,dy,style);
    if(shape==="sphere")edge='<circle r="'+a+'" '+style+'/>';
    if(shape==="cylinder"){
      const ring=Array.from({length:24},(_,i)=>[num(a*Math.cos(i*Math.PI/12)),num(b*Math.sin(i*Math.PI/12))].join(","));
      edge='<polygon points="'+ring.join(" ")+'" '+style+'/>';
    }
    // The prism's ridge runs parallel to X. Its footprint is a rectangle.
    if(shape==="triangular_prism")edge+=path("M"+(-a)+" 0H"+a,"#74818b",.23,'stroke-dasharray="1 1"');
    if(id==="Tray")edge+=rect(-a+6,-b+6,dx-12,dy-12,'fill="none" stroke="#667b86" stroke-width=".3"');
    const detail=fixture?dx+" × "+dy+" mm":id+"  /  "+hex;
    return '<g data-part="'+esc(id)+'" transform="translate('+num(x)+' '+num(-y)+')">'+edge+
      path("M-3 0H3M0 -3V3","#112832",.3)+
      path("M-4 -12H4",color,1.2)+label(0,-6.2,name,fixture?3.5:2.8,"middle",700)+
      label(0,7,detail,2.5)+label(0,11,num(x)+", "+num(y),2.55,"middle",500)+"</g>";
  }
  const scene=parts.map(footprint).join("");
  const jitter=kit.layout[0][8]||0;
  const mode=kit.anchors?L("Anchors","锚点")+(jitter?" ±"+jitter+" mm":""):L("Initial positions","初态");
  const title="COLORS  /  "+kit.title;
  const axes=path("M"+left+" 0h"+(cols*w)+"M0 "+(-top)+"v"+(2*h),"#71868e",.2,'stroke-dasharray="2 2"');
  const cross=path("M-4 0H4M0 -4V4","#0c4755",.36)+'<circle cx="0" cy="0" r="2" stroke="#0c4755" stroke-width=".24" fill="none"/>';
  let rulers=path("M0 0H100","#253b4a",.32);
  for(let i=0;i<=100;i+=5)rulers+=path("M"+i+" 0v-"+(i%50===0?4:i%10===0?2.6:1.3));
  function tile(col,row){
    const x=left+w*col,y=top-h*row,k=row*cols+col,code="AB"[row]+(col+1);
    const clip="tile"+code;
    const grid=Array.from({length:2*cols},(_,i)=>rect(right-cols*7+(i%cols)*7,9+Math.floor(i/cols)*6,6,5,
      'fill="'+(i===k?"#293c48":"#e7eced")+'" stroke="#73818b" stroke-width=".15"')).join("");
    const marks=[];
    for(let i=Math.ceil(x/10)*10;i<=x+w;i+=10){
      const d=i%50===0?3:1.4;
      marks.push(path("M"+(i-x)+" 0v"+d+"M"+(i-x)+" "+h+"v-"+d,"#768893",.18));
    }
    for(let j=Math.floor(y/10)*10;j>=y-h;j-=10){
      const d=j%50===0?3:1.4;
      marks.push(path("M0 "+(y-j)+"h"+d+"M"+w+" "+(y-j)+"h-"+d,"#768893",.18));
    }
    const heading=label(fx,13,"COLORS",5.5,"start",750)+label(fx+29,13,kit.title,4.4,"start",550)+
      label(right-cols*7-5,17,code,7.5,"end",700)+grid+
      label(fx,20,mode+"   /   "+L("X right, Y away","X 向右，Y 向远处")+"   /   mm",3.2,"start")+
      label(wide?right-37:right,wide?20:26,"X  "+x+" … "+(x+w)+"     Y  "+(y-h)+" … "+y,3,"end",500)+
      label(wide?right-37:fx,wide?13:28,kit.episode||L("Custom scene","自定义场景"),2.6,wide?"end":"start",400,"#546774");
    const frame='<g transform="translate('+fx+' '+fy+')"><defs><clipPath id="'+clip+'">'+rect(0,0,w,h,"")+
      '</clipPath></defs><g clip-path="url(#'+clip+')"><g transform="translate('+(-x)+" "+y+')">'+
      axes+cross+scene+'</g></g>'+marks.join("")+rect(0,0,w,h,'stroke="#50646e" stroke-width=".22" fill="none"')+'</g>';
    const ry=wide?190:250;
    const footer='<g data-ruler="100" transform="translate('+fx+' '+ry+')">'+rulers+"</g>"+
      label(fx+50,ry+5.3,"100 mm",3,"middle",650)+
      label(right,ry-2,L("A4 or Letter   /   100% scale","A4 或 Letter 纸   /   实际大小 100%"),3.5,"end",650)+
      (wide?"":label(right,254,"A1   A2   A3    /    B1   B2   B3",3.1,"end"))+
      label(wide?right:fx,wide?195:263,L("Check the ruler. Trim to the frame. Join row A above row B. Tape the back.",
        "先核对 100 mm 刻度，再沿细框裁切。A 排在上，B 排在下，对齐后从背面粘贴。"),3.2,wide?"end":"start",500);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="'+pw+'mm" height="'+ph+'mm" viewBox="0 0 '+pw+' '+ph+'" data-tile="'+code+'" role="img" aria-label="'+esc(title+" "+code)+'">'+heading+frame+footer+'</svg>';
  }
  const pages=Array.from({length:cols*2},(_,i)=>tile(i%cols,Math.floor(i/cols))).join("");
  const cuts=[path("M0 "+h+"h"+cols*w,"#778b99",.6,'stroke-dasharray="5 4"')];
  for(let i=1;i<cols;i++)cuts.push(path("M"+w*i+" 0v"+h*2,"#778b99",.6,'stroke-dasharray="5 4"'));
  const overview='<svg viewBox="0 0 '+cols*w+' '+h*2+'" aria-label="'+L("Assembled layout","拼合预览")+'">'+
    '<g transform="translate('+(-left)+" "+top+')">'+axes+cross+scene+'</g>'+cuts.join("")+'</svg>';
  return '<!doctype html><html lang="'+L("en","zh-CN")+'"><head><meta charset="utf-8">'+
    '<meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'+
    '<title>'+esc(title+' / 1:1')+'</title><style>'+
    '*{box-sizing:border-box}html,body{margin:0;padding:0}body{font-family:Arial,"Microsoft YaHei",sans-serif;color:#1e303d}'+
    'svg{display:block;margin:0 auto}header{margin:0 auto;max-width:206mm;padding:24px 0 0;line-height:1.55}'+
    'h1{font-size:21px;margin:0 0 6px}@media screen{body{background:#eef1f3;padding:0 12px 24px}svg{width:100%;max-width:206mm;height:auto;background:white;margin:0 auto 16px;box-shadow:0 2px 8px #193e4d15}header svg{margin-top:18px}}'+
    '@page{size:'+orientation+';margin:0}@media print{header{display:none}svg{'+pageSize+'break-inside:avoid;break-after:page}svg:last-child{break-after:auto}}'+
    '</style></head><body><header><h1>'+esc(title)+'</h1>'+L(
      "Print "+cols*2+" single-sided pages on A4 or US Letter in "+orientation+" at 100%. Turn off margins, scaling and headers. Check the 100 mm bar on page one before printing the rest. The table center is (0, 0).",
      "选择 A4 或 Letter 纸，"+(wide?"横向":"纵向")+"、单面、无边距、缩放 100%，关闭页眉和页脚。共 "+cols*2+" 页，先核对第一页 100 毫米标尺，再打印其余页。桌面中心为 (0, 0)。")+overview+'</header>'+pages+'</body></html>';
}
