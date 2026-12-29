// Experimental local, source-timed image bank. No generated images or model weights.
export const OUTER_LIP=[61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146];
export const INNER_LIP=[78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95];
export const LIP_IDS=[...INNER_LIP,...OUTER_LIP];
const W=192,H=128,MAX=24,clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const median=a=>{const s=[...a].sort((x,y)=>x-y);return s[Math.floor(s.length/2)]??0;};
const rgbMedian=a=>[0,1,2].map(c=>median(a.map(p=>p[c])));
const linear=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;};
const area=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
function inside(x,y,p){let yes=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const a=p[i],b=p[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])yes=!yes;}return yes;}
export function patchPoints(rings){
 const inner=rings.slice(0,20),outer=rings.slice(20),center=[(inner[5][0]+inner[15][0])/2,(inner[5][1]+inner[15][1])/2];
 const width=Math.hypot(outer[0][0]-outer[10][0],outer[0][1]-outer[10][1]);
 const padding=distance=>outer.map(p=>{const d=Math.hypot(p[0]-center[0],p[1]-center[1]);return [p[0]+(p[0]-center[0])/Math.max(d,.001)*width*distance,p[1]+(p[1]-center[1])/Math.max(d,.001)*width*distance];});
 return [...inner,...outer,...padding(.08),...padding(.20),center];
}
export const PATCH_TRIANGLES=(()=>{const ids=[];for(let i=0;i<20;i++){
 const next=(i+1)%20;ids.push(80,i,next);
 for(let ring=0;ring<3;ring++){const a=ring*20,b=(ring+1)*20;ids.push(a+i,b+i,a+next,a+next,b+i,b+next);}
}return ids;})();
export function warpTriangles(source,target){
 const kept=[];let rejectedArea=0,total=0,nonzero=0;
 for(let i=0;i<PATCH_TRIANGLES.length;i+=3){
  const ids=PATCH_TRIANGLES.slice(i,i+3),a=area(...ids.map(k=>source[k])),b=area(...ids.map(k=>target[k]));
  if(!Number.isFinite(a+b))return [];
  total+=Math.abs(b);if(Math.abs(a)<1e-6||Math.abs(b)<1e-6){rejectedArea+=Math.abs(b);continue;}
  nonzero++;if(a*b<0){rejectedArea+=Math.abs(b);continue;}kept.push(...ids);
 }
 // Tiny concave lip-corner slivers can reverse while the usable surface remains
 // valid. Never draw those triangles; the existing mesh fills their small holes.
 return nonzero>80&&total>0&&rejectedArea/total<.025?kept:[];
}
export function validWarp(source,target){return warpTriangles(source,target).length>0;}
export function sourceState(points,width,height){
 const p=points.map(v=>[v.x*width,v.y*height]),dx=p[291][0]-p[61][0],dy=p[291][1]-p[61][1],size=Math.hypot(dx,dy);
 if(size<48)return null;const x=[dx/size,dy/size],y=[-x[1],x[0]],center=[(p[13][0]+p[14][0])/2,(p[13][1]+p[14][1])/2];
 const local=id=>[(p[id][0]-center[0])*x[0]/size+(p[id][1]-center[1])*x[1]/size,(p[id][0]-center[0])*y[0]/size+(p[id][1]-center[1])*y[1]/size];
 const eye=Math.hypot(p[263][0]-p[33][0],p[263][1]-p[33][1]),eyeX=p[263][0]-p[33][0],eyeY=p[263][1]-p[33][1];
 const yaw=((p[1][0]-p[33][0])*eyeX+(p[1][1]-p[33][1])*eyeY)/(eye*eye)-.5;
 const gap=local(14)[1]-local(13)[1];if(Math.abs(yaw)>.15||gap<.035||gap>.65)return null;
 return {p,x,y,center,size,yaw,gap,roundness:size/eye,rings:LIP_IDS.map(local),upper:local(13)[1]-local(0)[1],lower:local(17)[1]-local(14)[1]};
}
export class MouthBank{
 constructor(){this.generation=0;this.reset();}
 reset(){this.generation++;this.canvas=null;this.lightCanvas=null;this.entries=[];this.active=[];this.seen=new Set();this.weights=new Map();this.rejected={};this.accepted=0;this.rendered=0;this.fallback=0;this.warpRejected=0;this.lastAttempt=-Infinity;this.lastBlend=null;this.lastReason='Waiting for real mouth observations';this.frozen=false;this.light=null;this.neutralLight=[];this.lastLight=-Infinity;this.gpu?.reset();}
 reject(reason){this.lastReason=reason;this.rejected[reason]=(this.rejected[reason]??0)+1;}
 lighting(data){
  const time=data.observationTime??data.sourceTime;if(data.count!==1||time-this.lastLight<.1)return;this.lastLight=time;
  const image=data.image,p=data.points,canvas=this.lightCanvas??=new OffscreenCanvas(16,8),ctx=canvas.getContext('2d',{willReadFrequently:true});
  [205,425].forEach((id,i)=>{const radius=Math.max(2,Math.abs(p[61].x-p[291].x)*image.width*.10);ctx.drawImage(image,p[id].x*image.width-radius,p[id].y*image.height-radius,radius*2,radius*2,i*8,0,8,8);});
  const pixels=ctx.getImageData(0,0,16,8).data,colours=[];for(let i=0;i<pixels.length;i+=4){const c=Array.from(pixels.subarray(i,i+3));if(Math.max(...c)<245&&Math.min(...c)>20)colours.push(c);}
  if(colours.length<96)return;const rgb=rgbMedian(colours);
  this.light=this.light?this.light.map((v,i)=>v+.2*clamp(rgb[i]-v,-12,12)):rgb;
  if(data.calibrationAccepted&&this.neutralLight.length<8)this.neutralLight.push(rgb);
 }
 observe(data,{repeatable=false,enabled=true}={}){
  this.lighting(data);if(!enabled||this.frozen)return;
  const time=data.observationTime??data.sourceTime;if(time-this.lastAttempt<.5)return;this.lastAttempt=time;
  if(data.count!==1){this.reject('Single face required');return;}const state=sourceState(data.points,data.image.width,data.image.height);
  if(!state){this.reject('Need a frontal, detailed open mouth');return;}
  const key=Math.round(data.sourceTime*30);if(repeatable&&this.seen.has(key)){this.reject('Repeated source frame');return;}
  const canvas=this.canvas??=new OffscreenCanvas(W,H),ctx=canvas.getContext('2d',{willReadFrequently:true}),{size,center,x,y}=state;
  const scale=W/(size*2);ctx.setTransform(scale*x[0],scale*y[0],scale*x[1],scale*y[1],W/2-scale*(x[0]*center[0]+x[1]*center[1]),H/2-scale*(y[0]*center[0]+y[1]*center[1]));ctx.clearRect(-data.image.width,-data.image.height,data.image.width*3,data.image.height*3);ctx.drawImage(data.image,0,0);ctx.resetTransform();
  const image=ctx.getImageData(0,0,W,H),pixels=image.data,face=[234,93,132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361,323,454,4].map(id=>{
   const p=state.p[id],u=((p[0]-center[0])*x[0]+(p[1]-center[1])*x[1])/size,v=((p[0]-center[0])*y[0]+(p[1]-center[1])*y[1])/size;return [W/2+u*W/2,H/2+v*W/2];});
  let detail=0,n=0,clipped=0;
  for(let row=0;row<H;row++)for(let col=0;col<W;col++){
   const i=(row*W+col)*4;if(!inside(col+.5,row+.5,face)){pixels.fill(0,i,i+4);continue;}
   if(col>W*.20&&col<W*.80&&row>H*.30&&row<H*.70){const l=.2126*pixels[i]+.7152*pixels[i+1]+.0722*pixels[i+2];if(col>0)detail+=Math.abs(l-(.2126*pixels[i-4]+.7152*pixels[i-3]+.0722*pixels[i-2]));n++;clipped+=l<5||l>248;}
  }
  detail/=Math.max(1,n);if(detail<.65||clipped/Math.max(1,n)>.15){this.reject('Soft or clipped mouth sample');return;}
  const points=patchPoints(state.rings),uv=points.map(p=>[.5+p[0]/2,.5+p[1]/2*W/H]);
  if(uv.some(p=>p.some(v=>v<.01||v>.99))){this.reject('Mouth patch outside crop');return;}
  const bin=Math.min(4,Math.floor(state.gap/.1)),roundBin=state.roundness<.45?0:state.roundness>.58?2:1;
  const score=detail*Math.sqrt(size),same=this.entries.filter(e=>e.bin===bin&&e.roundBin===roundBin);
  let replace=same.length>=2?same.reduce((a,b)=>a.score<b.score?a:b):null;
  if(replace&&score<replace.score*1.03){this.reject('No sharper state sample');return;}
  if(!replace&&this.entries.length>=MAX)replace=this.entries.reduce((a,b)=>a.score<b.score?a:b);
  const slot=replace?.slot??this.entries.length,revision=(replace?.revision??0)+1;
  this.weights.delete(slot);
  const entry={slot,revision,time:data.sourceTime,observationTime:time,gap:state.gap,roundness:state.roundness,yaw:state.yaw,upper:state.upper,lower:state.lower,points,uv,pixels:new Uint8Array(pixels),score,bin,roundBin,detail,nativeWidth:size,skin:this.light?[...this.light]:null};
  this.entries=this.entries.filter(e=>e.slot!==slot);this.entries.push(entry);this.accepted++;if(repeatable){this.seen.add(key);if(this.seen.size>2048)this.seen.delete(this.seen.values().next().value);}
  this.lastReason='Real mouth texture captured';
 }
 select(target,time,mode='blend'){
  const eligible=this.entries.filter(e=>e.observationTime<time&&Math.abs(e.yaw-target.yaw)<.14&&target.gap>=.035&&Math.abs(e.gap-target.gap)<.15&&target.gap/e.gap>.4&&target.gap/e.gap<2.2).map(e=>({entry:e,cost:((e.gap-target.gap)/.10)**2+((e.roundness-target.roundness)/.13)**2+((e.yaw-target.yaw)/.10)**2})).sort((a,b)=>a.cost-b.cost);
  const chosen=eligible.filter(e=>e.cost<4).slice(0,mode==='nearest'?1:3),desired=new Map();
  const sum=chosen.reduce((s,v)=>s+Math.exp(-v.cost)*Math.sqrt(v.entry.score),0);
  for(const v of chosen)desired.set(v.entry.slot,Math.exp(-v.cost)*Math.sqrt(v.entry.score)/sum);
  const dt=this.lastBlend===null?1:clamp(time-this.lastBlend,0,.1),alpha=1-Math.exp(-dt/.15);this.lastBlend=time;
  const result=[];for(const entry of this.entries){if(entry.observationTime>=time){this.weights.set(entry.slot,0);continue;}const weight=(this.weights.get(entry.slot)??0)+alpha*((desired.get(entry.slot)??0)-(this.weights.get(entry.slot)??0));this.weights.set(entry.slot,weight);if(weight>.015&&Math.abs(entry.gap-target.gap)<.2)result.push({entry,weight});}
  return result;
 }
 gain(skin){return skin&&this.light?skin.map((v,i)=>clamp(linear(this.light[i])/Math.max(.005,linear(v)),.85,1.15)):[1,1,1];}
 baseGain(){return this.neutralLight.length>=3?this.gain(rgbMedian(this.neutralLight)):[1,1,1];}
 shape(){return {upper:clamp(median(this.entries.map(e=>e.upper)),.03,.16),lower:clamp(median(this.entries.map(e=>e.lower)),.03,.16)};}
 summary(){return {mode:'Experimental real-image mouth bank',stored:this.entries.length,accepted:this.accepted,frozen:this.frozen,active:this.active,rendered:this.rendered,fallback:this.fallback,warpRejected:this.warpRejected??0,reason:this.lastReason,rejected:{...this.rejected},bins:[0,1,2,3,4].map(bin=>this.entries.filter(e=>e.bin===bin).length),entries:this.entries.map(({slot,time,gap,roundness,detail,nativeWidth})=>({slot,time,gap,roundness,detail,nativeWidth})),shape:this.shape(),light:this.light,uploads:false};}
 close(){this.gpu?.close();this.gpu=null;this.entries=[];this.weights.clear();this.seen.clear();this.canvas=null;this.lightCanvas=null;this.light=null;this.neutralLight=[];}
}

const PATCH_SHADER=`
struct Light{gain:vec4f};@group(0) @binding(0) var tex:texture_2d<f32>;@group(0) @binding(1) var smp:sampler;@group(0) @binding(2) var<uniform> light:Light;
struct Out{@builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) alpha:f32};
@vertex fn vs(@location(0) xy:vec2f,@location(1) uv:vec2f,@location(2) alpha:f32)->Out{var o:Out;o.pos=vec4f(xy.x/256.-1.,1.-xy.y/256.,0.,1.);o.uv=uv;o.alpha=alpha;return o;}
fn dec(c:vec3f)->vec3f{return select(c/12.92,pow((c+.055)/1.055,vec3f(2.4)),c>vec3f(.04045));}
fn enc(c0:vec3f)->vec3f{let c=clamp(c0,vec3f(0),vec3f(1));return select(c*12.92,1.055*pow(c,vec3f(1./2.4))-.055,c>vec3f(.0031308));}
@fragment fn fs(i:Out)->@location(0) vec4f{let c=textureSampleLevel(tex,smp,i.uv,0.);let a=smoothstep(0.,1.,i.alpha)*light.gain.w;let rgb=enc(dec(c.rgb/max(c.a,.001))*light.gain.xyz);return vec4f(rgb*c.a*a,c.a*a);}`;
const BLEND_SHADER=`
@group(0) @binding(0) var tex:texture_2d<f32>;@group(0) @binding(1) var smp:sampler;
@vertex fn vs(@builtin(vertex_index) id:u32)->@builtin(position) vec4f{var p=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3));return vec4f(p[id],0,1);}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{return textureSampleLevel(tex,smp,p.xy/1024.,0.);}`;
export async function prepareBankGPU(bank,mouth){
 const d=mouth.device,resources=[],texture=(w,h)=>{const t=d.createTexture({size:[w,h],format:'rgba8unorm',usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST|GPUTextureUsage.RENDER_ATTACHMENT});resources.push(t);return t;};
 const shader=d.createShaderModule({code:PATCH_SHADER}),blend=d.createShaderModule({code:BLEND_SHADER});
 const pipeline=await d.createRenderPipelineAsync({layout:'auto',vertex:{module:shader,entryPoint:'vs',buffers:[{arrayStride:20,attributes:[{shaderLocation:0,offset:0,format:'float32x2'},{shaderLocation:1,offset:8,format:'float32x2'},{shaderLocation:2,offset:16,format:'float32'}]}]},fragment:{module:shader,entryPoint:'fs',targets:[{format:'rgba8unorm',blend:{color:{srcFactor:'one',dstFactor:'one'},alpha:{srcFactor:'one',dstFactor:'one'}}}]}});
 const compose=await d.createRenderPipelineAsync({layout:'auto',vertex:{module:blend,entryPoint:'vs'},fragment:{module:blend,entryPoint:'fs',targets:[{format:'rgba8unorm',blend:{color:{srcFactor:'one',dstFactor:'one-minus-src-alpha'},alpha:{srcFactor:'one',dstFactor:'one-minus-src-alpha'}}}]}});
 if(mouth.closed)throw new DOMException('Stopped','AbortError');
 const sampler=d.createSampler({magFilter:'linear',minFilter:'linear'}),layer=texture(1024,1024),cache=new Map();
 const composeGroup=d.createBindGroup({layout:compose.getBindGroupLayout(0),entries:[{binding:0,resource:layer.createView()},{binding:1,resource:sampler}]});
 bank.gpu={reset(){for(const item of cache.values())for(const resource of [item.tex,item.vertices,item.light]){resource.destroy();const index=resources.indexOf(resource);if(index>=0)resources.splice(index,1);}cache.clear();},close(){for(const r of resources)r.destroy();resources.length=0;cache.clear();},draw(encoder,target,selection,points,{lighting=false}={}){
  const valid=[];
  for(const {entry,weight} of selection){
   const triangles=warpTriangles(entry.points,points);if(!triangles.length){bank.warpRejected++;continue;}let item=cache.get(entry.slot);
   if(!item){const tex=texture(W,H),vertices=d.createBuffer({size:PATCH_TRIANGLES.length*20,usage:GPUBufferUsage.VERTEX|GPUBufferUsage.COPY_DST}),light=d.createBuffer({size:16,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST});resources.push(vertices,light);item={tex,vertices,light,revision:-1};item.group=d.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[{binding:0,resource:tex.createView()},{binding:1,resource:sampler},{binding:2,resource:{buffer:light}}]});cache.set(entry.slot,item);}
   if(item.revision!==entry.revision){d.queue.writeTexture({texture:item.tex},entry.pixels,{bytesPerRow:W*4},[W,H]);item.revision=entry.revision;}
   const vertices=new Float32Array(triangles.length*5);triangles.forEach((id,i)=>vertices.set([...points[id],...entry.uv[id],id>=60&&id<80?0:1],i*5));d.queue.writeBuffer(item.vertices,0,vertices);valid.push({...item,count:triangles.length,weight,gain:lighting?bank.gain(entry.skin):[1,1,1]});
  }
  if(!valid.length){bank.fallback++;return false;}
  const total=Math.min(1,selection.reduce((sum,item)=>sum+item.weight,0)),usable=valid.reduce((sum,item)=>sum+item.weight,0);
  bank.active=selection.filter(s=>valid.some(v=>cache.get(s.entry.slot)?.vertices===v.vertices)).map(s=>({slot:s.entry.slot,time:s.entry.time,weight:s.weight/usable*total}));
  for(const item of valid)d.queue.writeBuffer(item.light,0,new Float32Array([...item.gain,item.weight/usable*total]));
  const pass=encoder.beginRenderPass({colorAttachments:[{view:layer.createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}]});pass.setPipeline(pipeline);for(const item of valid){pass.setBindGroup(0,item.group);pass.setVertexBuffer(0,item.vertices);pass.draw(item.count);}pass.end();
  const composite=encoder.beginRenderPass({colorAttachments:[{view:target.createView(),loadOp:'load',storeOp:'store'}]});composite.setPipeline(compose);composite.setBindGroup(0,composeGroup);composite.draw(3);composite.end();bank.rendered++;return true;
 }};return bank.gpu;
}
