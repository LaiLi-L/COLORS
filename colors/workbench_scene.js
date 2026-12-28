// Orthographic illustration in the same observer-frame millimeters as the editor.
// All model coordinates are projected by this camera, including shadows,
// annotations and the editing grid. A pointer is unprojected onto the table.
function studioScene(overhead) {
  "use strict";
  const angle = overhead ? 0 : 16 * Math.PI / 180;
  const elevation = overhead ? Math.PI / 2 : 46 * Math.PI / 180;
  const c = Math.cos(angle), s = Math.sin(angle);
  const v = Math.sin(elevation), h = Math.cos(elevation);
  const origin = overhead ? 200 : 216;
  const round = n => Math.round(n * 100) / 100;
  const project = (x,y,z=0) => [
    330 + c*x + s*y,
    origin + v*(s*x - c*y) - h*z
  ];
  function ground(x,y) {
    const u=x-330, w=(y-origin)/v;
    return [c*u+s*w, s*u-c*w];
  }
  const xy = p => round(p[0])+" "+round(p[1]);
  const line = (points, attrs) => '<path d="M'+points.map(xy).join("L")+'" fill="none" '+attrs+'/>';
  const label = (x,y,value,css="label") =>
    '<text class="'+css+'" x="'+round(x)+'" y="'+round(y)+'">'+value+'</text>';
  function smoothed(points,radius) {
    // Round the corners of the projected faces by a fixed distance in mm.
    const parts=[];
    for(let i=0;i<points.length;i++){
      const [x,y]=points[i];
      function toward(j) {
        const [a,b]=points[(i+j+points.length)%points.length];
        const f=Math.min(.43,radius/Math.hypot(a-x,b-y));
        return [x+f*(a-x),y+f*(b-y)];
      }
      parts.push((i?"L":"M")+xy(toward(-1))+"Q"+xy([x,y])+" "+xy(toward(1)));
    }
    return parts.join("")+"Z";
  }
  const face = (points,fill,radius=1,attrs="") =>
    '<path d="'+smoothed(points,radius)+'" fill="'+fill+'" '+attrs+'/>';
  function footprint(x,y,a,b,z=0) {
    return [project(x-a,y+b,z),project(x+a,y+b,z),project(x+a,y-b,z),project(x-a,y-b,z)];
  }
  function shadow(bottom,height) {
    if(overhead)return "";
    // A wide, diffuse cast extends to the right. The contact edge stays put.
    const cast=bottom.map(([x,y])=>[x+.39*height,y+.105*height]);
    return '<g class="shadow" pointer-events="none">' +
      face(cast,"currentColor",5,'filter="url(#penumbra)" opacity=".48"')+
      face(bottom,"currentColor",3,'filter="url(#contact)" opacity=".68"')+
      '</g>';
  }
  function box(bottom,top,material,r=1.5) {
    const [upper,front,right]=material;
    let out="";
    if(!overhead) {
      out+=face([top[2],top[1],bottom[1],bottom[2]],right,r);
      out+=face([top[3],top[2],bottom[2],bottom[3]],front,r);
      out+=line([top[2],bottom[2]],'stroke="'+right+'" stroke-width=".7"');
    }
    out+=face(top,upper,r,'stroke="'+upper+'" stroke-width=".55"');
    if(!overhead)out+=line([top[3],top[2],top[1]],'stroke="white" stroke-opacity=".26" stroke-width=".8"');
    return out;
  }
  function pedestal(x,y,name,z=27,half=45) {
    const foot=footprint(x,y,half,half);
    const top=footprint(x,y,half,half,z);
    const center=project(x,y);
    if(overhead){
      const [u,w]=center;
      return face(top,"var(--platform)",4,'class="padEdge"')+
        [[-1,-1],[1,-1],[-1,1],[1,1]].map(([a,b])=>
          '<circle class="pin" cx="'+(u+a*(half-8))+'" cy="'+(w+b*(half-8))+'" r="1.6"/>').join("")+
        label(u,w+5,name);
    }
    return shadow(foot,z)+box(foot,top,["var(--topFace)","var(--frontFace)","var(--rightFace)"],2.5)+
      label(center[0],y>0?top[0][1]-11:foot[2][1]+21,name);
  }
  function tray(x,y,name,id) {
    const foot=footprint(x,y,70,61), rim=footprint(x,y,70,61,61);
    const opening=footprint(x,y,64,55,61), base=footprint(x,y,64,55,6);
    const center=project(x,y);
    if(overhead){
      return face(rim,"var(--trayRail)",6,'class="padEdge"')+
        face(opening,"var(--trayFloor)",3,'class="padEdge"')+
        label(center[0],center[1]+5,name);
    }
    const mask="tray-"+id;
    let out=shadow(foot,61)+
      '<defs><clipPath id="'+mask+'"><path d="'+smoothed(opening,3.5)+'"/></clipPath></defs>'+
      '<g clip-path="url(#'+mask+')">'+face(opening,"var(--trayBase)",1);
    if(!overhead) {
      out+=face([opening[0],opening[1],base[1],base[0]],"var(--trayBack)",0)
        +face([opening[0],opening[3],base[3],base[0]],"var(--traySide)",0);
    }
    out+=line([base[3],base[0],base[1]],'stroke="#222935" stroke-width="6" opacity=".24" filter="url(#cavity)"')+
      line([opening[0],opening[1],opening[2],opening[3],opening[0]],'stroke="#273249" stroke-width="6" opacity=".2" filter="url(#cavity)"')+
      '</g>';
    if(!overhead) {
      out+=face([rim[2],rim[1],foot[1],foot[2]],"var(--rightFace)",2.6)+
        face([rim[3],rim[2],foot[2],foot[3]],"var(--frontFace)",2.6)+
        line([rim[2],foot[2]],'stroke="var(--rightFace)" stroke-width=".8"');
    }
    out+='<path fill-rule="evenodd" d="'+smoothed(rim,3.8)+smoothed(opening,3.5)+
      '" fill="var(--topFace)" stroke="var(--topFace)" stroke-width=".5"/>';
    return out+label(center[0],y>0?rim[0][1]-11:foot[2][1]+21,name);
  }
  function fixtures(arena,words,id) {
    if(arena==="cubes")return tray(-155,-105,words.tray,id)+pedestal(155,-105,words.platform);
    if(arena==="pads")return [-180,-60,60,180].map((x,i)=>pedestal(x,86,"ABCD"[i],26,46)).join("");
    const base=footprint(0,65,23,23);
    const center=project(0,65);
    return tray(218,77,words.tray,id)+pedestal(-214,77,words.platform)+
      shadow(base,12)+box(base,footprint(0,65,23,23,12),["#818892","#6b717b","#555b67"],1.8)+
      (id==="main"?label(center[0],base[0][1]-19,words.center):"");
  }
  // The dashed outline denotes a placement on the bare table, not a fourth prop.
  function destinations(active,words,from) {
    const regions=[
      ["inside",words.tray,-155,70,61,61],
      ["place",words.table,0,38,34,0],
      ["on",words.platform,155,45,45,27]
    ];
    return regions.map(([key,name,x,a,b,z])=>{
      const y=-105, selected=key===active;
      const p=project(x,y,z);
      const bounds=footprint(x,y,a,b,z);
      let route="";
      if(selected){
        const [u,v]=project(...from);
        const dx=p[0]-u,dy=p[1]-v;
        const length=Math.hypot(dx,dy);
        const stops=[Math.min(.4,35/length),1-Math.min(.48,(overhead?b+9:b*.62+7)/length)];
        route=line(stops.map(t=>[u+t*dx,v+t*dy]),'class="targetRoute"');
      }
      return route+'<g role="button" tabindex="0" aria-pressed="'+selected+'" aria-label="'+name+
        '" data-goal="'+key+'">'+face(bounds,"transparent",5,'class="dropArea"')+
        (key==="place"?label(p[0],p[1]+5,name):"")+'</g>';
    }).join("");
  }
  function color(rgb,amount=0) {
    return "rgb("+rgb.map(channel=>Math.round(
      amount<0?channel*(1+amount):channel+(255-channel)*amount
    )).join(",")+")";
  }
  function roundBody(x,y,r,rgb,ball) {
    const [a,b]=project(x,y,2*r), [k,m]=project(x,y,r), [u,w]=project(x,y);
    const footprint=Array.from({length:16},(_,i)=>project(x+r*Math.cos(i*Math.PI/8),y+r*Math.sin(i*Math.PI/8)));
    let out=shadow(footprint,2*r);
    if(ball) {
      const disk='<circle cx="'+k+'" cy="'+m+'" r="'+r+'" fill="';
      return out+disk+color(rgb)+'"/>'+disk+'url(#sphereLight)"/>';
    }
    const arc="a"+r+" "+round(r*v)+" 0 0 1 -"+2*r+" 0";
    const body='<path d="M'+xy([u-r,w])+"L"+xy([a-r,b])+"l"+2*r+" 0L"+xy([u+r,w])+arc+'Z" fill="';
    if(!overhead)out+=body+color(rgb)+'"/>'+body+'url(#cylinderBody)"/>';
    return out+'<ellipse cx="'+a+'" cy="'+b+'" rx="'+r+'" ry="'+round(r*v)+
      '" fill="'+color(rgb,.2)+'" stroke="white" stroke-opacity=".15" stroke-width=".8"/>';
  }
  function solid(o) {
    const [x,y]=o.xy, rgb=o.rgb, a=o.size/2;
    if(o.shape==="sphere"||o.shape==="cylinder")return roundBody(x,y,o.shape==="sphere"?21:20,rgb,o.shape==="sphere");
    const b=o.shape==="cuboid"?32:o.shape==="triangular_prism"?28:a;
    const foot=footprint(x,y,a,b);
    if(o.shape==="triangular_prism"){
      const left=project(x-a,y,44), right=project(x+a,y,44);
      return shadow(foot,36)+face([left,right,foot[1],foot[0]],color(rgb,-.19))+
        face([right,foot[1],foot[2]],color(rgb,-.31))+
        face([left,right,foot[2],foot[3]],color(rgb,.1))+
        line([left,right],'stroke="white" stroke-width=".7" stroke-opacity=".35"');
    }
    if(overhead)return face(foot,color(rgb),3.5,'class="planCube"');
    return shadow(foot,2*a)+box(foot,footprint(x,y,a,b,2*a),
      [color(rgb,.19),color(rgb,-.025),color(rgb,-.29)],1.25);
  }
  function grid(editing,jitter,id,arena="cubes") {
    const full=arena!=="cubes", baseline=full?-180:-26;
    let out='<g class="ruler" pointer-events="none">';
    if(overhead){
      const pattern="grid-"+id;
      out+='<rect x="20" y="13" width="620" height="374" rx="3" fill="var(--table)"/>'+
        '<defs><pattern id="'+pattern+'" patternUnits="userSpaceOnUse" x="-7.5" y="-12.5" width="25" height="25">'+
        '<circle cx="12.5" cy="12.5" r=".9" fill="var(--dot)"/></pattern></defs>'+
        '<rect x="20" y="13" width="620" height="374" rx="3" fill="url(#'+pattern+')" class="surface"/>';
      if(editing){
        for(let x=-250;x<=250;x+=25){
          const major=x%100===0;
          out+=line([project(x,185),project(x,major?176:181)],'class="tick"');
          if(major)out+=label(...project(x,baseline),x,"axis");
        }
        for(let y=full?-150:0;y<=150;y+=50)out+=label(...project(-289,y-4),y,"axis");
        out+=label(...project(285,baseline),"X →","axis")+label(...project(-289,165),"Y ↑","axis");
      }
    }else{
      for(let x=-250;x<=250;x+=50)out+=line([project(x,-165),project(x,165)],'class="grid"');
      for(let y=-150;y<=150;y+=50)out+=line([project(-275,y),project(275,y)],'class="grid"');
    }
    out+='</g>';
    if(editing){
      const bounds=full?footprint(0,0,250,160):footprint(0,80,250-jitter,80-jitter);
      out+=face(bounds,"none",.2,'class="bounds" stroke-dasharray="4 5"');
      if(!overhead)for(let i=-200;i<=200;i+=100)out+=label(...project(i,full?-178:-18),i,"axis ruler");
    }
    return out;
  }
  // Use the free side of the table. In the editor a label can move above
  // or below its cube, or fall back to the index in a tightly packed row.
  function captions(ordered,{arena,editing,selected,description,focus,fixedParts}){
    const occupied=[];
    const intersects=([l,t,r,b])=>occupied.some(([x,y,u,w])=>l<u&&r>x&&t<w&&b>y);
    if(editing) {
      if(overhead)occupied.push(arena==="cubes"?[26,213,634,233]:[26,368,634,392]);
      for(const {o,p:[x,y]} of ordered){
        const a=(c+s)*o.size/2;
        occupied.push([x-a-4,y-a*v-h*o.size-4,x+a+4,y+a*v+4]);
      }
      const fixtures=fixedParts||[[-155,-105,140,122],[155,-105,90,90]];
      for(const [x,y,w,depth] of fixtures){
        const f=footprint(x,y,w/2,depth/2);
        occupied.push([f[3][0],f[0][1]-(w===140?61:27)*h,f[1][0],f[2][1]]);
      }
    }
    let out="";
    // Only the editor needs to reserve label space for the selected cube.
    const labels=editing?ordered.slice().sort((a,b)=>Number(b.i===selected)-Number(a.i===selected)):ordered;
    for(const {o,i,p:[x,y]} of labels){
      const a=(c+s)*o.size/2;
      const radius=o.shape==="cuboid"?47:o.shape==="triangular_prism"?42:38;
      const above=y-Math.max(a*v+h*o.size,editing&&i===focus?radius*v:0)-15;
      const below=y+Math.max(a*v,focus>=0?radius*v:0)+24;
      const name=description(o,i,false);
      if(!editing){
        out+=label(x,arena==="cubes"?above:Math.min(391,below),name);
        continue;
      }
      for(const value of [name,name.slice(0,2)]){
        const w=Array.from(value).reduce((n,ch)=>n+(ch.charCodeAt(0)>127?9:4.9),3);
        const baseline=[above,below,above-25,below+25].find(d=>
          d>=22&&d<391&&x-w>0&&x+w<660&&!intersects([x-w,d-18,x+w,d+6])
        );
        if(baseline===undefined)continue;
        occupied.push([x-w,baseline-18,x+w,baseline+6]);
        out+=label(x,baseline,value);
        break;
      }
    }
    return out;
  }
  function actors(objects,options) {
    const {selected=-1,editing=false,focus=-1,goal,description,target=-1,dragging}=options;
    const ordered=objects.map((o,i)=>({o,i,p:project(...o.xy)}))
      .sort((a,b)=>a.p[1]-b.p[1]);
    let out="";
    if(dragging&&overhead){
      const [u,w]=objects[selected].xy;
      out+=line([project(-270,w),project(270,w)],'class="guide"')+
        line([project(u,options.arena==="cubes"?-12:-170),project(u,173)],'class="guide"');
    }
    if(goal&&focus>=0) {
      const [x,y]=project(...objects[focus].xy),[dx,dy]=project(...goal);
      const radians=Math.atan2(dy-y,dx-x);
      const b=xy([dx-18*Math.cos(radians),dy-18*Math.sin(radians)]);
      const a=xy([x+43*Math.cos(radians),y+43*Math.sin(radians)]);
      out+='<g class="annotations"><path class="route" d="M'+a+"L"+b+'"/>'+
        '<ellipse class="route" cx="'+dx+'" cy="'+dy+'" rx="18" ry="'+18*v+'"/></g>';
    }
    for(const {o,i,p} of ordered) {
      const [x,y]=p, [u,w]=o.xy;
      const control=editing?' class="anchor" role="button" aria-label="'+description(o,i,true)+
        '" tabindex="0" data-block="'+i+'" aria-pressed="'+(selected===i)+'"':"";
      out+='<g'+control+'>';
      if(editing) {
        out+='<rect x="'+(x-34)+'" y="'+(y-(overhead?34:53))+'" width="68" height="'+(overhead?68:85)+'" fill="transparent"/>';
        const depth=o.shape==="cuboid"?64:o.shape==="triangular_prism"?56:o.size;
        if(i===selected)out+=face(footprint(u,w,o.size/2+6,depth/2+6),
          "none",4,'class="selection" stroke-width="1.8"');
      }
      if(i===focus) {
        const r=o.shape==="cuboid"?47:o.shape==="triangular_prism"?42:38;
        out+='<ellipse class="annotations" cx="'+x+'" cy="'+y+'" rx="'+r+'" ry="'+r*v+'"/>';
      }
      out+=solid(o);
      if(editing&&i===target){
        const [tx,ty]=project(u,w,o.size);
        out+='<g transform="translate('+xy([tx,ty])+')" class="aim">'+
          '<circle r="6" stroke="white" stroke-width="1.7" fill="none"/><circle r="2" fill="white"/></g>';
      }
      out+="</g>";
    }
    return out+captions(ordered,options);
  }
  return {ground,grid,fixtures,actors,destinations};
}
