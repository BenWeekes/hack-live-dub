// Conservative 2D texture-preview experiment. Not a personalized rig or live material.
const SIZE=128,MAX_REVISIONS=24;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const linear=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;};
const srgb=v=>255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055);
const byteLinear=Float64Array.from({length:256},(_,i)=>linear(i));
const luma=(p,i)=>.2126*p[i]+.7152*p[i+1]+.0722*p[i+2];

// Source pixel → initial-reference pixel similarity transform, using rigid eye anchors.
export function eyeTransform(source,target){
  const sx=source[1].x-source[0].x,sy=source[1].y-source[0].y;
  const tx=target[1].x-target[0].x,ty=target[1].y-target[0].y,d=sx*sx+sy*sy;
  if(d<1e-6)throw new Error('Degenerate eye anchors');
  const a=(tx*sx+ty*sy)/d,b=(ty*sx-tx*sy)/d;
  return {a,b,c:-b,d:a,e:target[0].x-a*source[0].x+b*source[0].y,
    f:target[0].y-b*source[0].x-a*source[0].y};
}
export function imageQuality(pixels,mask,width){
  let sum=0,clipped=0,detail=0,n=0;
  for(let i=0;i<mask.length;i++)if(mask[i]){
    const y=luma(pixels,i*4);sum+=y;clipped+=y<12||y>245;
    if(i%width>0&&i>=width&&mask[i-1]&&mask[i-width])detail+=Math.abs(y-luma(pixels,(i-1)*4))+Math.abs(y-luma(pixels,(i-width)*4));
    n++;
  }
  return {mean:sum/Math.max(1,n),clipped:clipped/Math.max(1,n),detail:detail/Math.max(1,n),pixels:n};
}
// Immutable initial reference; lip core and all pixels outside the mask are invariant.
export function refineTexture(initial,current,observation,mask,gain){
  const out=new Uint8ClampedArray(current);let changed=0,total=0,max=0;
  for(let i=0;i<mask.length;i++)if(mask[i]){
    let delta=0;
    for(let c=0;c<3;c++){
      const j=i*4+c,base=byteLinear[initial[j]],old=byteLinear[current[j]];
      const target=byteLinear[observation[j]]/gain;
      let proposed=old+.12*(target-old);
      proposed=clamp(proposed,base-.035,base+.035);
      const value=clamp(srgb(Math.max(0,proposed)),Math.max(0,initial[j]-12,current[j]-2),Math.min(255,initial[j]+12,current[j]+2));
      out[j]=value;delta=Math.max(delta,Math.abs(out[j]-current[j]));
      total+=Math.abs(out[j]-initial[j]);max=Math.max(max,Math.abs(out[j]-initial[j]));
    }
    if(delta)changed++;
  }
  return {pixels:out,changed,meanDrift:total/Math.max(1,mask.reduce((a,x)=>a+(x?3:0),0)),maxDrift:max};
}
function inside(x,y,polygon){
  let yes=false;
  for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
    const a=polygon[i],b=polygon[j];
    if((a.y>y)!==(b.y>y)&&x<(b.x-a.x)*(y-a.y)/(b.y-a.y)+a.x)yes=!yes;
  }
  return yes;
}
export class AppearanceHistory{
  constructor(){this.reset();}
  reset(){
    this.entries=[];this.events=[];this.rejected={};this.observed=0;this.attempts=0;this.updates=0;
    this.lastAttempt=-Infinity;this.dwell=null;this.lastTime=null;this.lastReason='Waiting for neutral calibration';
    this.reference=null;this.current=null;this.paused=false;this.error=null;
    this.initial=null;this.initialQuality=null;this.mask=null;
    this.calibrationCount=0;this.calibrated=false;this.origin=null;this.dwellMs=0;this.runState='idle';
    this.seen=new Set();
    if(this.canvas)this.canvas.width=SIZE;
  }
  reject(reason,time){
    if(!this.current){this.reference=null;this.mask=null;}
    this.lastReason=reason;this.rejected[reason]=(this.rejected[reason]||0)+1;
    if(!this.events.length||this.events.at(-1).reason!==reason){this.events.push({time,reason});if(this.events.length>60)this.events.shift();}
  }
  observe(data,{calibrated,calibrationAccepted=false,calibrationCount=0,reason,paused,repeatable=false}){
    this.observed++;this.paused=paused;const t=data.observationTime??data.sourceTime;
    this.calibrated=calibrated;this.calibrationCount=calibrationCount;
    const gap=this.lastTime!==null?t-this.lastTime:0;this.lastTime=t;
    if(this.error)return;
    // Reuse an already admitted calibration observation for the initial preview only.
    // Later learning still requires complete calibration and the full closure dwell.
    const seed=!this.current&&calibrationAccepted;
    if(paused||(!calibrated&&!seed)||reason||data.count!==1){this.dwell=null;this.dwellMs=0;this.reject(paused?'Paused':(reason||(data.count!==1?'Missing or multiple faces':'Waiting for calibration')),t);return;}
    if(!seed){
      if(gap<0||gap>.2)this.dwell=null;
      if(this.dwell===null)this.dwell=t;
      this.dwellMs=Math.min(250,Math.max(0,(t-this.dwell)*1000));
      if(t-this.dwell<.25){this.reject('Waiting for 250 ms stable closure',t);return;}
      if(t-this.lastAttempt<.5)return;
    }else{this.dwell=null;this.dwellMs=0;}
    const key=repeatable?Math.round(data.sourceTime*30):null;
    if(key!==null&&this.seen.has(key)){this.reject('Repeated clip frame · no new evidence',t);return;}
    this.lastAttempt=t;this.attempts++;
    try{
      const p=data.points,image=data.image,pts=p.map(v=>({x:v.x*image.width,y:v.y*image.height}));
      if(!this.reference){
        const x=Math.min(pts[234].x,pts[454].x)-2,y=pts[4].y-3;
        const w=Math.abs(pts[454].x-pts[234].x)+4,h=pts[152].y-y+5;
        if(x<0||y<0||x+w>image.width||y+h>image.height||w<20||h<15){this.reject('Lower face crop clipped or too small',t);return;}
        this.reference={eyes:[pts[33],pts[263]],crop:{x,y,w,h},points:pts,nativeMouthWidth:Math.hypot(pts[61].x-pts[291].x,pts[61].y-pts[291].y)};
        this.mask=this.makeMask();
      }
      const canvas=this.canvas??=Object.assign(document.createElement('canvas'),{width:SIZE,height:SIZE});
      const ctx=canvas.getContext('2d',{willReadFrequently:true}),ref=this.reference,{x,y,w,h}=ref.crop;
      const m=eyeTransform([pts[33],pts[263]],ref.eyes),project=v=>({x:m.a*v.x+m.c*v.y+m.e,y:m.b*v.x+m.d*v.y+m.f});
      const eyeSpan=Math.hypot(ref.eyes[1].x-ref.eyes[0].x,ref.eyes[1].y-ref.eyes[0].y);
      // Identity/expression drift after rigid alignment. This is not a full occlusion test.
      const residual=Math.max(...[1,4,98,327,152,61,291].map(i=>{const q=project(pts[i]),r=ref.points[i];return Math.hypot(q.x-r.x,q.y-r.y)/eyeSpan;}));
      if(residual>.045){this.reject('Registration or expression mismatch',t);return;}
      ctx.resetTransform();ctx.clearRect(0,0,SIZE,SIZE);
      ctx.setTransform(SIZE/w*m.a,SIZE/h*m.b,SIZE/w*m.c,SIZE/h*m.d,SIZE/w*(m.e-x),SIZE/h*(m.f-y));
      ctx.drawImage(image,0,0);ctx.resetTransform();
      const pixels=ctx.getImageData(0,0,SIZE,SIZE).data;
      if(pixels.some((v,i)=>i%4===3&&v<255)){this.reject('Incomplete registered crop',t);return;}
      const quality=imageQuality(pixels,this.mask,SIZE);
      if(quality.pixels<80||quality.mean<25||quality.mean>225||quality.clipped>.03){this.reject('Clipped or dark skin sample',t);return;}
      if(key!==null){this.seen.add(key);if(this.seen.size>2048)this.seen.delete(this.seen.values().next().value);}
      if(!this.current){
        this.initial=new Uint8ClampedArray(pixels);this.current=new Uint8ClampedArray(pixels);this.initialQuality=quality;
        this.origin=seed?'admitted calibration sample':'stable closure after calibration';
        this.add(t,quality,0,0,seed?'Initial calibration texture':'Initial registered texture',data.sourceTime);
        this.lastReason=seed?'Initial texture retained from calibration':'Initial texture captured';return;
      }
      const gain=quality.mean/this.initialQuality.mean;
      if(gain<.92||gain>1.08){this.reject('Lighting changed by more than 8%',t);return;}
      if(quality.detail<this.initialQuality.detail*.85){this.reject('Softer than initial sample',t);return;}
      // Convert the luma exposure estimate to an approximate linear gain before learning.
      const linearGain=linear(quality.mean)/linear(this.initialQuality.mean);
      const skinErrors=[];
      for(let i=0;i<this.mask.length;i++)if(this.mask[i])skinErrors.push(Math.abs(luma(pixels,i*4)/gain-luma(this.initial,i*4)));
      skinErrors.sort((a,b)=>a-b);
      if(skinErrors[Math.floor(skinErrors.length*.9)]>24){this.reject('Skin differs: expression, shadow or occlusion',t);return;}
      const result=refineTexture(this.initial,this.current,pixels,this.mask,linearGain);
      if(!result.changed){this.reject('No material pixel change',t);return;}
      this.current=result.pixels;this.updates++;this.add(t,quality,result.meanDrift,result.maxDrift,'Exterior texture candidate',data.sourceTime);
      this.lastReason='Candidate recorded; visible improvement unproven';
    }catch(error){this.error=error.name||'Appearance error';this.reject('Appearance capture failed: '+this.error,t);}
  }
  makeMask(){
    const r=this.reference,p=r.points,{x,y,w,h}=r.crop,point=q=>({x:(q.x-x)*SIZE/w,y:(q.y-y)*SIZE/h});
    const polygon=[234,93,132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361,323,454,4].map(i=>point(p[i]));
    const a=point(p[61]),b=point(p[291]),lip=point(p[13]),lower=point(p[14]);
    const cx=(a.x+b.x)/2,cy=(lip.y+lower.y)/2,rx=Math.abs(a.x-b.x)*.8,ry=Math.max(4,Math.abs(a.x-b.x)*.38);
    const mask=new Uint8Array(SIZE*SIZE);
    for(let row=2;row<SIZE-2;row++)for(let col=2;col<SIZE-2;col++){
      if(((col-cx)/rx)**2+((row-cy)/ry)**2<=1)continue;
      // Erode support by two preview pixels to protect the outer boundary.
      if([[0,0],[-2,0],[2,0],[0,-2],[0,2]].every(([dx,dy])=>inside(col+dx,row+dy,polygon)))mask[row*SIZE+col]=1;
    }
    return mask;
  }
  add(observationTime,quality,meanDrift,maxDrift,label,time=observationTime){
    this.entries.push({revision:this.updates,time,observationTime,quality,meanDrift,maxDrift,label,pixels:new Uint8ClampedArray(this.current)});
    if(this.entries.length>MAX_REVISIONS)this.entries.splice(1,1); // Always retain the initial reference.
  }
  summary(){
    return {algorithmVersion:2,mode:'local texture preview only',sourceAudioQuiet:'not measured; visual gate only',
      runState:this.runState,calibrationComplete:this.calibrated,calibrationCount:this.calibrationCount,
      baselineOrigin:this.origin,stableClosureMs:this.dwellMs,
      observed:this.observed,attempts:this.attempts,updates:this.updates,paused:this.paused,
      lastReason:this.lastReason,rejected:{...this.rejected},error:this.error,
      nativeMouthWidth:this.reference?.nativeMouthWidth,storedRevisions:this.entries.length,
      revisions:this.entries.map(({pixels,...metadata})=>metadata),events:this.events.slice(),
      renderedMouth:false,perceptualImprovement:'not established'};
  }
}

// Explicit local history viewer: no image upload, persistent storage or automatic playback.
export class AppearancePanel{
  constructor(){
    this.history=new AppearanceHistory();this.selected=0;
    document.getElementById('revision').oninput=()=>{document.getElementById('followLatest').checked=false;this.selected=Number(document.getElementById('revision').value);this.render();};
    document.getElementById('followLatest').onchange=()=>{if(document.getElementById('followLatest').checked)this.selected=Math.max(0,this.history.entries.length-1);this.render();};
    document.getElementById('showInitial').onchange=()=>this.render();
  }
  reset(){this.history.reset();this.selected=0;document.getElementById('followLatest').checked=true;document.getElementById('showInitial').checked=false;this.render();}
  setRunState(state){this.history.runState=state;this.render();}
  observe(data,context){
    const previous=this.history.entries.length,updates=this.history.updates,chosen=this.history.entries[this.selected]?.revision;
    this.history.observe(data,context);
    if(this.history.entries.length!==previous||this.history.updates!==updates){
      this.selected=document.getElementById('followLatest').checked?this.history.entries.length-1:Math.max(0,this.history.entries.findIndex(e=>e.revision===chosen));this.render();
    }
  }
  render(){
    const $=id=>document.getElementById(id),h=this.history,entries=h.entries;
    const stopped=h.runState==='stopped';
    $('appearanceStatus').textContent=stopped?(entries.length?(h.updates?'Stopped · texture candidates available for comparison':'Stopped · initial texture captured, no later sample qualified'):'Stopped · no initial texture passed the capture checks'):h.lastReason;
    const phase=stopped?'Collection finished.':h.calibrated?'Calibration complete.':`Calibration: ${h.calibrationCount}/8.`;
    $('appearanceStats').textContent=`${h.updates} candidate updates · ${h.attempts} sampled attempts · ${entries.length}/24 stored revisions. ${phase} `+(h.reference?`Source mouth width: ${h.reference.nativeMouthWidth.toFixed(1)} pixels; previews are enlarged.`:stopped?'See the rejection reasons below.':'Waiting for an admitted neutral calibration image.');
    $('closureProgress').value=h.dwellMs;
    $('closureLabel').textContent=stopped?'Collection stopped. Last gate: '+h.lastReason:!h.calibrated?'The initial preview can be retained during calibration; later updates require all eight samples.':`Stable closure: ${Math.round(h.dwellMs)}/250 ms. ${h.lastReason}`;
    $('appearanceCandidateFigure').hidden=entries.length<2;
    $('appearanceEmpty').hidden=entries.length>=2;
    $('appearanceEmpty').textContent=entries.length?(stopped?'Initial reference is shown. No later update passed the checks in this run.':'Initial reference is shown. Waiting for a later qualifying observation.'):(stopped?'No reference captured; inspect rejection reasons or try a closer camera source.':'No initial reference yet. Waiting for a valid neutral calibration sample.');
    $('revision').max=Math.max(0,entries.length-1);$('revision').value=this.selected;$('revision').disabled=entries.length<2;
    const entry=entries[this.selected],initial=entries[0];
    for(const [id,item] of [['appearanceInitial',initial],['appearanceSelected',$('showInitial').checked?initial:entry]]){
      const canvas=$(id),ctx=canvas.getContext('2d');ctx.clearRect(0,0,SIZE,SIZE);
      if(item)ctx.putImageData(new ImageData(new Uint8ClampedArray(item.pixels),SIZE,SIZE),0,0);
    }
    $('revisionLabel').textContent=entry?`Revision ${entry.revision} · source ${entry.time.toFixed(2)}s · ${entry.label} · mean/max change ${entry.meanDrift.toFixed(2)}/${entry.maxDrift} RGB levels. Pixel change is not a quality score.`:'No texture captured yet.';
    const timelineKey=entries.map(e=>e.revision).join(',')+':'+this.selected;
    if(this.timelineKey!==timelineKey){this.timelineKey=timelineKey;$('appearanceTimeline').replaceChildren(...entries.map((item,index)=>{
      const button=document.createElement('button');button.textContent=`${item.revision===0?'Initial':'Candidate '+item.revision} · ${item.time.toFixed(2)}s`;
      button.setAttribute('aria-pressed',String(index===this.selected));button.onclick=()=>{$('followLatest').checked=false;this.selected=index;this.render();};return button;
    }));}
    $('appearanceReasons').textContent=Object.entries(h.rejected).map(([reason,count])=>`${reason}: ${count}`).join('\n')||'No rejected observations yet.';
  }
  summary(){return this.history.summary();}
}
