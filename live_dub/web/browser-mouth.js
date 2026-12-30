// Standalone browser-rendered personalized mesh. No model weights or renderer sibling imports.
const decode=(s,T)=>new T(Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer);
const toLinear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
export function toothReference(pixels,coverage=null){
 const values=[];
 for(let i=0;i<pixels.length;i+=4){if(coverage&&coverage[i+3]<240)continue;const r=pixels[i]/255,g=pixels[i+1]/255,b=pixels[i+2]/255,max=Math.max(r,g,b),min=Math.min(r,g,b);if(max>.4&&(max-min)/max<.22&&pixels[i+3]>240)values.push(.2126*toLinear(r)+.7152*toLinear(g)+.0722*toLinear(b));}
 values.sort((a,b)=>a-b);return values.length?values[Math.floor(values.length/2)]:toLinear(.65);
}
// Static semantic material masks, restricted to actual mesh UV coverage.
export function interiorPalette(pixels,coverage,role,layout=null){
 const mask=new Uint8Array(pixels.length),samples=[[],[],[]],luma=c=>.2126*c[0]+.7152*c[1]+.0722*c[2];
 for(let i=0;i<pixels.length;i+=4){
  const c=[pixels[i]/255,pixels[i+1]/255,pixels[i+2]/255],high=Math.max(...c),low=Math.min(...c),lum=luma(c);
  // The authorized reference atlas stores dentition in its left strip. Its baked
  // brown lighting is not a reliable tooth classifier. Other layouts need metadata.
  const tooth=layout?((i/4)%layout.width)/Math.max(1,layout.width-1)<layout.teethUMax:lum>.25&&(high-low)/Math.max(high,.001)<.35&&c[0]<c[1]*1.4;
  const region=role==='bag'?2:tooth?0:lum<.14?2:1;mask[i+region]=255;mask[i+3]=255;
  // Coverage bounds statistics, not the semantic texture: eroding its triangle
  // edges leaves almost no usable mask on a thin, subpixel tooth surface.
  if(role==='bag'||coverage[i+3]>=240)samples[region].push(lum);
 }
 const reference=samples.map((a,i)=>{a.sort((x,y)=>x-y);return a[Math.floor(a.length/2)]??[.65,.35,.08][i];});
 // The tooth strip includes intentionally occluded/dark surfaces. A flat palette
 // match must not turn those into another bright row of teeth. Alpha here stores
 // a material shadow factor, not surface opacity; region RGB keeps its semantics.
 for(let i=0;i<pixels.length;i+=4)if(mask[i]){
  const lum=luma([pixels[i]/255,pixels[i+1]/255,pixels[i+2]/255]);
  mask[i+3]=Math.round(Math.max(.08,Math.min(1,lum/Math.max(.05,reference[0])))*255);
 }
 return {mask,reference};
}
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

const percentile=(values,p)=>{const a=[...values].sort((x,y)=>x-y);return a[Math.min(a.length-1,Math.floor((a.length-1)*p))]??0;};
// Learn a speaker's range, never their instantaneous source articulation.
export class OpeningProfile{
 constructor(){this.reset();}
 reset(){this.ready=false;this.source=[];this.driver=[];this.neutral=[];this.seen=new Set();this.lastSource=-Infinity;this.lastDriver=-Infinity;this.autoScale=1;this.lastScaleTime=null;this.scale=1;this.geometryTarget=null;}
 observe(data){
  const time=data.observationTime??data.sourceTime;if(data.count!==1||time-this.lastSource<.1)return;this.lastSource=time;
  const p=data.points,w=data.image.width,h=data.image.height,dx=(p[291].x-p[61].x)*w,dy=(p[291].y-p[61].y)*h,width=Math.hypot(dx,dy);
  const frontal=(p[1].x-p[33].x)/(p[263].x-p[33].x);if(width<32||frontal<.3||frontal>.7)return;
  const gap=Math.abs(((p[14].y-p[13].y)*h*dx-(p[14].x-p[13].x)*w*dy)/(width*width));if(!Number.isFinite(gap)||gap>.9)return;
  const key=Math.round(data.sourceTime*30);if(data.repeatable&&this.seen.has(key))return;
  if(data.repeatable){this.seen.add(key);if(this.seen.size>2048)this.seen.delete(this.seen.values().next().value);}
  this.source.push(gap);if(this.source.length>160)this.source.shift();if(data.calibrationAccepted&&this.neutral.length<8)this.neutral.push(gap);
 }
 driverChanged(){this.ready=false;this.driver=[];this.lastDriver=-Infinity;this.geometryTarget=null;}
 observeDriver(gap,time){if(!Number.isFinite(gap)||gap<0||gap>.9||time-this.lastDriver<.1)return;this.lastDriver=time;this.driver.push(gap);if(this.driver.length>160)this.driver.shift();}
 ranges(){const rest=percentile(this.neutral.length?this.neutral:this.source,.5),source=this.source.map(v=>Math.max(0,v-rest)).filter(v=>v>.04),driver=this.driver.filter(v=>v>.04);return {source:percentile(source,.95),driver:percentile(driver,.95),sourceActive:source.length,driverActive:driver.length};}
 fit(time,{enabled=true,trim=1}={}){
  const ranges=this.ranges();this.ready=this.source.length>=30&&this.driver.length>=30&&ranges.sourceActive>=8&&ranges.driverActive>=8&&ranges.driver>.05;
  const target=this.ready?clamp(this.geometryTarget??ranges.source/ranges.driver,.5,2):this.autoScale;
  const dt=this.lastScaleTime===null?0:clamp(time-this.lastScaleTime,0,.1);this.lastScaleTime=time;
  this.autoScale+=clamp(target-this.autoScale,-.2*dt,.2*dt);
  this.scale=clamp((enabled?this.autoScale:1)*trim,.5,2);return this.scale;
 }
 summary(){return {mode:'Source range fitting; translated articulation retained',ready:!!this.ready,sourceSamples:this.source.length,driverSamples:this.driver.length,range:this.ranges(),geometryTarget:this.geometryTarget,automaticScale:this.autoScale,effectiveScale:this.scale};}
}

const ANCHORS=[33,133,362,263,168,6,197,195,5,4,1,98,327];
const OUTLINE=[234,93,132,58,172,136,468,469,470,365,397,288,361,323,454];
const SOURCE_SUPPORT_COUNT=17;
// Current source silhouette, including only a tapered central upper-neck extension.
export function sourceSupport(points){
 const extended=extendNeck(points),chin=points[152];
 for(const i of [468,470])extended[i]=extended[i].map((v,d)=>v*.8+(chin[d]+(extended[i][d]-points[i===468?150:379][d]))*.2);
 return [234,93,132,58,172,136,150,468,469,470,379,365,397,288,361,323,454].map(i=>extended[i]);
}
const supportShader=`
@group(0) @binding(6) var<storage,read> sourceBoundary:array<vec2f>;
fn sourceDistance(q:vec2f)->f32{
 if(any(q<=sourceBoundary[17])||any(q>=sourceBoundary[18])){return -1.;}
 var inside=false;var distance=1e6;
 for(var i:u32=0;i<17;i++){
  let a=sourceBoundary[i];let b=sourceBoundary[(i+1)%17];let ab=b-a;
  distance=min(distance,length(q-a-ab*clamp(dot(q-a,ab)/max(dot(ab,ab),1e-6),0.,1.)));
  if((a.y>q.y)!=(b.y>q.y)){if(q.x<(b.x-a.x)*(q.y-a.y)/(b.y-a.y)+a.x){inside=!inside;}}
 }
 return select(-distance,distance,inside);
}
`;
export function extendNeck(p){
  const out=p.slice(0,468).map(q=>[q[0],q[1]]),width=Math.hypot(out[61][0]-out[291][0],out[61][1]-out[291][1]);
  const dx=out[263][0]-out[33][0],dy=out[263][1]-out[33][1],length=Math.hypot(dx,dy);
  let v=[-dy/length,dx/length];if((out[152][0]-out[168][0])*v[0]+(out[152][1]-out[168][1])*v[1]<0)v=v.map(x=>-x);
  [150,152,379].forEach((id,i)=>out.push([out[id][0]+width*[.45,.55,.45][i]*v[0],out[id][1]+width*[.45,.55,.45][i]*v[1]]));return out;
}
export function rigidFit(reference,observed){
  const weights=ANCHORS.map((_,i)=>i<4?.125:.5/9),a=[0,0],b=[0,0];
  ANCHORS.forEach((id,i)=>{for(let d=0;d<2;d++){a[d]+=reference[id][d]*weights[i];b[d]+=observed[id][d]*weights[i];}});
  let numA=0,numB=0,den=0;
  ANCHORS.forEach((id,i)=>{const x=reference[id][0]-a[0],y=reference[id][1]-a[1],u=observed[id][0]-b[0],v=observed[id][1]-b[1],w=weights[i];numA+=w*(x*u+y*v);numB+=w*(x*v-y*u);den+=w*(x*x+y*y);});
  if(den<1e-6)throw Error('Degenerate rigid face anchors');
  const s=numA/den,t=numB/den,tx=b[0]-s*a[0]+t*a[1],ty=b[1]-t*a[0]-s*a[1];
  const residuals=ANCHORS.map(id=>Math.hypot(s*reference[id][0]-t*reference[id][1]+tx-observed[id][0],t*reference[id][0]+s*reference[id][1]+ty-observed[id][1])).sort((x,y)=>x-y);
  return {a:s,b:t,tx,ty,scale:Math.hypot(s,t),residual:residuals[Math.floor(.9*(residuals.length-1))]};
}
export function triangulate(points){
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys),scale=Math.max(Math.max(...xs)-x,Math.max(...ys)-y);
 if(!(scale>0))throw Error('Degenerate identity domain');
 const p=points.map(q=>[(q[0]-x)/scale,(q[1]-y)/scale]),n=p.length;p.push([-20,-1],[20,-1],[0,20]);
 const triangle=(a,b,c)=>{
  const u=p[a],v=p[b],w=p[c],d=2*(u[0]*(v[1]-w[1])+v[0]*(w[1]-u[1])+w[0]*(u[1]-v[1]));if(Math.abs(d)<1e-14)return null;
  const q=u[0]**2+u[1]**2,r=v[0]**2+v[1]**2,s=w[0]**2+w[1]**2;
  const cx=(q*(v[1]-w[1])+r*(w[1]-u[1])+s*(u[1]-v[1]))/d,cy=(q*(w[0]-v[0])+r*(u[0]-w[0])+s*(v[0]-u[0]))/d;
  return {ids:[a,b,c],cx,cy,r2:(cx-u[0])**2+(cy-u[1])**2};
 };
 let triangles=[triangle(n,n+1,n+2)];
 for(let i=0;i<n;i++){
  const edges=new Map(),kept=[];
  for(const t of triangles){
   if((p[i][0]-t.cx)**2+(p[i][1]-t.cy)**2<=t.r2+1e-12){
    for(let k=0;k<3;k++){const a=t.ids[k],b=t.ids[(k+1)%3],key=Math.min(a,b)+','+Math.max(a,b);if(edges.has(key))edges.delete(key);else edges.set(key,[a,b]);}
   }else kept.push(t);
  }
  for(const [a,b] of edges.values()){const t=triangle(a,b,i);if(t)kept.push(t);}triangles=kept;
 }
 return triangles.filter(t=>t.ids.every(i=>i<n)).flatMap(t=>t.ids);
}
export async function loadMouthAssets(signal,withReference){
  const root=new URL('browser-mouth/',location.href),manifest=await fetch(new URL('manifest.json',root),{signal}).then(r=>{if(!r.ok)throw Error('Browser mouth assets not prepared');return r.json();});
  const checked=async name=>{
    const response=await fetch(new URL(name,root),{signal});if(!response.ok)throw Error('Browser mouth asset unavailable');
    const bytes=await response.arrayBuffer();if(bytes.byteLength!==manifest[name].bytes)throw Error('Browser mouth asset length mismatch');
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    if(hash!==manifest[name].sha256)throw Error('Browser mouth asset integrity mismatch');return bytes;
  };
  const rig=JSON.parse(new TextDecoder().decode(await checked('rig.json')));
  let reference=null,media=null;const languages={};
  if(withReference){
    reference=JSON.parse(new TextDecoder().decode(await checked('reference.json')));media=await checked('reference.mp4');
    if(manifest['languages.json']){
      const catalog=JSON.parse(new TextDecoder().decode(await checked('languages.json')));
      await Promise.all(Object.entries(catalog.languages).map(async([code,entry])=>{
        if(!['fr','es','de','en'].includes(code)||entry.motion!==`language-${code}.json`||entry.audio!==`audio-${code}.m4a`)throw Error('Unexpected reference catalog entry');
        const [motion,audio]=await Promise.all([checked(entry.motion),checked(entry.audio)]);
        languages[code]={label:entry.label,motion:JSON.parse(new TextDecoder().decode(motion)),audio};
      }));
      reference=languages.fr.motion;
    }
  }
  if(rig.schema!==1||rig.reference.length!==471||rig.primitives.length!==4)throw Error('Unsupported mouth rig schema');
  return {rig,reference,media,languages};
}

const mapShader=`
@group(0) @binding(0) var<uniform> screen:vec4f;
struct VOut{@builtin(position) position:vec4f,@location(0) source:vec2f};
@vertex fn vs(@location(0) canonical:vec2f,@location(1) source:vec2f)->VOut {
 let q=(canonical-screen.zw)/screen.xy;var o:VOut;o.position=vec4f(q.x*2.-1.,1.-q.y*2.,0.,1.);o.source=source;return o;
}
@fragment fn fs(i:VOut)->@location(0) vec4f{return vec4f(i.source,1.,1.);}`;
const common=`
struct Globals {size:vec4f,pose:vec4f,camera:vec4f,identityInfo:vec4f,jaw:vec4f,jaw2:vec4f,candidateRegion:vec4f,flags:vec4f};
fn triangle(i:u32)->vec4f {var p=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3));return vec4f(p[i],0,1);}
`;
const backgroundShader=common+supportShader+`
@group(0) @binding(0) var image:texture_2d<f32>;
@group(0) @binding(1) var smp:sampler;
@group(0) @binding(2) var<uniform> g:Globals;
@group(0) @binding(3) var rigColour:texture_2d<f32>;
@group(0) @binding(4) var inverseMap:texture_2d<f32>;
@group(0) @binding(5) var<storage,read> outline:array<vec2f>;
@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{return triangle(i);}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{
 var q=p.xy;
 let untouched=textureSampleLevel(image,smp,p.xy/g.size.xy,0.);
 if(g.identityInfo.w<.5){return untouched;}
 let support=sourceDistance(p.xy);
 let inset=max(1.5,g.jaw2.z*.04);let feather=max(2.,g.identityInfo.z);
 // Never move or resample the surrounding scene. The source and generated supports
 // are separate: a neutral atlas boundary cannot authorize current background pixels.
 if(support<=inset){return untouched;}
 let dx=p.xy-g.pose.zw;let den=g.pose.x*g.pose.x+g.pose.y*g.pose.y;
 let neutral=vec2f(g.pose.x*dx.x+g.pose.y*dx.y,-g.pose.y*dx.x+g.pose.x*dx.y)/den;
 let local=neutral-g.camera.zw;
 if(any(local<vec2f(1))||any(local>=g.flags.zw-vec2f(1))){return untouched;}
 let at=local-vec2f(.5);let lo=vec2i(floor(at));let f=fract(at);
 let a=mix(textureLoad(inverseMap,lo,0),textureLoad(inverseMap,lo+vec2i(1,0),0),f.x);
 let b=mix(textureLoad(inverseMap,lo+vec2i(0,1),0),textureLoad(inverseMap,lo+vec2i(1,1),0),f.x);let mapped=mix(a,b,f.y);
 if(mapped.z<.999){return untouched;}
 var isInside=false;var distance=1e6;let count=u32(g.flags.y);
 for(var i:u32=0;i<count;i++){
  let aa=outline[i];let bb=outline[(i+1)%count];let ab=bb-aa;
  distance=min(distance,length(neutral-aa-ab*clamp(dot(neutral-aa,ab)/max(dot(ab,ab),1e-6),0.,1.)));
  if((aa.y>neutral.y)!=(bb.y>neutral.y)){if(neutral.x<(bb.x-aa.x)*(neutral.y-aa.y)/(bb.y-aa.y)+aa.x){isInside=!isInside;}}
 }
 if(!isInside){return untouched;}
 let generated=textureSampleLevel(rigColour,smp,mapped.xy/512.,0.);let neutralInset=inset/sqrt(den);
 let alpha=min(smoothstep(neutralInset,neutralInset+g.identityInfo.z,distance),smoothstep(inset,inset+feather,support))*generated.a;
 // A missing/transparent overlay cannot authorize a warp of the source.
 // Fade jaw sampling with the actual visible mask, not a broader face polygon.
 if(alpha<=.0001){return untouched;}
 if(g.identityInfo.w>.5&&abs(g.jaw2.y)>.05){
  let vertical=g.jaw.zw;let horizontal=vec2f(vertical.y,-vertical.x);
  let d=q-g.jaw.xy;let x=dot(d,horizontal)-g.jaw2.w;let y=dot(d,vertical);
  let height=g.jaw2.x;let extent=max(g.jaw2.z*.75,abs(g.jaw2.y)*2.5);
  if(abs(x)<g.jaw2.z&&y>0.&&y<height+extent){
   let lateral=x/g.jaw2.z;let displacement=g.jaw2.y*clamp(1.-lateral*lateral,0.,1.);
   var sy=y/(1.+displacement/height);
   if(y>height+displacement&&y<height+extent){
    sy=clamp(y-displacement,height,height+extent);
    for(var k=0;k<5;k++){let t=clamp((sy-height)/extent,0.,1.);let f=1.-t*t*(3.-2.*t);let deriv=1.+displacement*(-6.*t+6.*t*t)/extent;sy=clamp(sy-(sy+displacement*f-y)/max(deriv,.25),height,height+extent);}
   }
   let candidate=q+(sy-y)*vertical;
   if(sourceDistance(candidate)>inset){q=mix(q,candidate,alpha);}
  }
 }
 let original=textureSampleLevel(image,smp,q/g.size.xy,0.);
 let foreground=generated.rgb/max(generated.a,.001);
 return vec4f(mix(original.rgb,foreground,alpha),1.);
}`;
const captureShader=common+supportShader+`
@group(0) @binding(0) var sourceImage:texture_2d<f32>;
@group(0) @binding(1) var smp:sampler;
@group(0) @binding(2) var currentMap:texture_2d<f32>;
@group(0) @binding(3) var previous:texture_2d<f32>;
@group(0) @binding(4) var<uniform> info:vec4f;
@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{return triangle(i);}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{
 let q=vec2i(p.xy);let mapped=textureLoad(currentMap,q,0);let old=textureLoad(previous,q,0);
 if(mapped.z<.99){return old;}
 if(sourceDistance(mapped.xy)<=info.w){return old;}
 let c=textureSampleLevel(sourceImage,smp,mapped.xy/info.xy,0.);return mix(old,c,info.z);
}`;
const meshShader=common+`
struct Vertex{position:vec4f,uv:vec4f};
struct Params{config:vec4f,weights:array<vec4f,8>,offsets:array<vec4f,8>,style:vec4f,materialReference:vec4f};
@group(0) @binding(0) var mapping:texture_2d<f32>;
@group(0) @binding(1) var smp:sampler;
@group(0) @binding(2) var identity:texture_2d<f32>;
@group(0) @binding(3) var<storage,read> outline:array<vec2f>;
@group(0) @binding(4) var<uniform> g:Globals;
@group(0) @binding(5) var refined:texture_2d<f32>;
struct Materials {lip:vec4f,tooth:vec4f,cavity:vec4f,tissue:vec4f};
@group(0) @binding(6) var<uniform> material:Materials;
@group(0) @binding(7) var lipMask:texture_2d<f32>;
@group(0) @binding(8) var<uniform> lightingGain:vec4f;
@group(1) @binding(0) var<storage,read> vertices:array<Vertex>;
@group(1) @binding(1) var<storage,read> morphs:array<vec4f>;
@group(1) @binding(2) var<uniform> p:Params;
@group(1) @binding(3) var colour:texture_2d<f32>;
@group(1) @binding(4) var regions:texture_2d<f32>;
fn mapPoint(q:vec2f)->vec3f{
 let point=clamp(q-vec2f(.5),vec2f(0),vec2f(510.999));let low=vec2i(floor(point));let f=fract(point);
 let a=mix(textureLoad(mapping,low,0),textureLoad(mapping,low+vec2i(1,0),0),f.x);
 let b=mix(textureLoad(mapping,low+vec2i(0,1),0),textureLoad(mapping,low+vec2i(1,1),0),f.x);
 return mix(a,b,f.y).xyz;
}
fn project(v:vec3f)->vec3f{let c=vec3f(v.x,-v.y,-v.z)+vec3f(g.camera.xy,g.size.w);return vec3f(c.xy/c.z*g.size.z+vec2f(256),c.z);}
struct Out{@builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) neutral:vec2f,@location(2) fitted:vec2f,@location(3) valid:f32,@location(4) canonical:vec2f};
@vertex fn vs(@builtin(vertex_index) id:u32)->Out{
 var base=vertices[id].position.xyz;var moving=base;
 for(var k:u32=0;k<u32(p.config.x);k++){let delta=morphs[k*u32(p.config.y)+id].xyz;base+=delta*p.offsets[k/4][k%4];moving+=delta*p.weights[k/4][k%4];}
 moving.y=base.y+(moving.y-base.y)*p.style.x;
 let q=project(moving);let fit=mapPoint(q.xy);let neutral=mapPoint(project(base).xy);
 var o:Out;o.pos=vec4f((q.x/256.-1.)*q.z,(1.-q.y/256.)*q.z,200./199.*q.z-200./199.,q.z);
 o.uv=vertices[id].uv.xy;o.neutral=neutral.xy;o.fitted=fit.xy;o.valid=min(fit.z,neutral.z);o.canonical=project(base).xy;return o;
}
fn alphaAt(q:vec2f)->f32{
 var isInside=false;var distance=1e6;let count=u32(g.flags.y);
 for(var i:u32=0;i<count;i++){
  let a=outline[i];let b=outline[(i+1)%count];let ab=b-a;let edge=a+ab*clamp(dot(q-a,ab)/max(dot(ab,ab),1e-6),0.,1.);
  distance=min(distance,length(q-edge));
  if((a.y>q.y)!=(b.y>q.y)){if(q.x<(b.x-a.x)*(q.y-a.y)/(b.y-a.y)+a.x){isInside=!isInside;}}
 }
 if(!isInside){return 0.;}return clamp(distance/g.identityInfo.z,0.,1.);
}
fn dec(c:vec3f)->vec3f{return select(c/12.92,pow((c+.055)/1.055,vec3f(2.4)),c>vec3f(.04045));}
fn enc(c0:vec3f)->vec3f{let c=clamp(c0,vec3f(0),vec3f(1));return select(c*12.92,1.055*pow(c,vec3f(1./2.4))-.055,c>vec3f(.0031308));}
@fragment fn fs(i:Out)->@location(0) vec4f{
 var alpha=1.;
 var c:vec3f;
 if(p.config.z>1.5){
  let captured=textureSampleLevel(identity,smp,i.canonical/512.,0.);alpha=captured.a;c=captured.rgb/max(alpha,.001);
  let local=(i.neutral-g.candidateRegion.xy)/g.candidateRegion.zw;
  if(g.flags.x>.5&&all(local>=vec2f(0))&&all(local<=vec2f(1))){c=textureSampleLevel(refined,smp,local,0.).rgb;}
  c=clamp(c+material.lip.xyz*textureSampleLevel(lipMask,smp,i.canonical/512.,0.).r,vec3f(0),vec3f(1));
  if(p.style.w>.5){c=vec3f(0);}
 }else{
  let dims=vec2f(textureDimensions(colour));let uv=(i.uv*(dims-1.)+.5)/dims;c=textureSampleLevel(colour,smp,uv,0.).rgb;
  let regionSample=textureSampleLevel(regions,smp,uv,0.);let region=regionSample.rgb;
  if(p.style.w>.5){return vec4f(region,1.);}
  let m=max(c.r,max(c.g,c.b));let h=smoothstep(.35,.8,m);let s=1.-smoothstep(.08,.42,m);
  let gain=select(vec3f(1),mix(vec3f(1),vec3f(.74,.69,.64),h),p.config.z>.5);
  let isTooth=smoothstep(.35,.55,m)*(1.-smoothstep(.22,.4,(m-min(c.r,min(c.g,c.b)))/max(m,.001)))*select(0.,1.,p.config.z>.5);
  let isTissue=smoothstep(.03,.15,c.r-c.g)*(1.-isTooth);
  let base=dec(c);let observed=mix(vec3f(1),clamp(material.tissue.xyz/vec3f(130./255.,65./255.,60./255.),vec3f(.88),vec3f(1.12)),isTissue*material.tissue.w);
  let fill=mix(vec3f(.035,.018,.012),clamp(vec3f(.035,.018,.012)*.7+dec(material.cavity.xyz)*.3,vec3f(.004),vec3f(.055)),material.cavity.w);
  let textureLuma=dot(c,vec3f(.2126,.7152,.0722));c=enc(base*gain*observed+fill*s);
  // Match the observed tooth base instead of multiplying an already-darkened
  // generic texture. Keep bounded relative texture shading and exclude pink tissue.
  let shade=clamp(dot(base,vec3f(.2126,.7152,.0722))/max(p.config.w,.01),.7,1.25);
  c=mix(c,enc(dec(material.tooth.xyz)*shade),isTooth*material.tooth.w);
  let valid=region*vec3f(material.tooth.w,material.tissue.w,material.cavity.w);let total=dot(valid,vec3f(1));
  if(total>.001){
   let weights=valid/total;let targetColour=material.tooth.xyz*weights.x+material.tissue.xyz*weights.y+material.cavity.xyz*weights.z;
   let residual=clamp(textureLuma-dot(p.materialReference.xyz,weights),-.06,.06)*p.style.z;
   let lit=clamp(targetColour+vec3f(residual),vec3f(0),vec3f(1));
   let shaded=mix(material.cavity.xyz,lit,regionSample.a);
   c=mix(c,mix(lit,shaded,weights.x),p.style.y*min(total,1.));
  }
 }
 if(p.style.w<.5&&any(abs(lightingGain.xyz-vec3f(1))>vec3f(.00001))){c=enc(dec(c)*lightingGain.xyz);}
 // Canonical colour is premultiplied, including transparent atlas boundaries.
 return vec4f(c*alpha,alpha);
}`;

export class BrowserMouth{
 static async create(device,context,canvas,assets,signal){
  const mouth=new BrowserMouth(device,context,canvas,assets);
  try{await mouth.initialize(signal);if(signal.aborted)throw new DOMException('Stopped','AbortError');return mouth;}
  catch(error){mouth.close();throw error;}
 }
 constructor(device,context,canvas,{rig,reference}){
  this.device=device;this.context=context;this.canvas=canvas;this.rig=rig;this.reference=reference;this.resources=[];
  this.referenceMode=!!reference;
  this.frames=0;this.generated=0;this.original=0;this.skipped=0;this.inFlight=0;this.reasons={};this.closed=false;this.lastReason='Waiting for neutral capture';
  this.clear();
 }
 buffer(data,usage){const b=this.device.createBuffer({size:Math.max(4,data.byteLength),usage,mappedAtCreation:true});new Uint8Array(b.getMappedRange()).set(new Uint8Array(data.buffer,data.byteOffset,data.byteLength));b.unmap();this.resources.push(b);return b;}
 texture(width,height,format='rgba8unorm',extra=0){const t=this.device.createTexture({size:[width,height],format,usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST|GPUTextureUsage.RENDER_ATTACHMENT|extra});this.resources.push(t);return t;}
 async initialize(signal){
  const d=this.device,format=navigator.gpu.getPreferredCanvasFormat();
  this.sampler=d.createSampler({magFilter:'linear',minFilter:'linear'});
  this.globals=d.createBuffer({size:128,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST});this.resources.push(this.globals);
  this.lightBuffer=this.buffer(new Float32Array([1,1,1,0]),GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
  this.materialBuffer=this.buffer(new Float32Array([0,0,0,0,1,1,1,0,.035,.018,.012,0,1,1,1,0]),GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
  const mask=new OffscreenCanvas(512,512),mc=mask.getContext('2d');mc.fillStyle='black';mc.fillRect(0,0,512,512);
  const polygon=ids=>{mc.beginPath();ids.forEach((id,i)=>mc[i?'lineTo':'moveTo'](...this.rig.reference[id]));mc.closePath();mc.fill();};
  mc.fillStyle='white';polygon([61,40,37,0,267,270,291,321,314,17,84,91]);mc.fillStyle='black';polygon([78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95]);
  this.lipMask=this.texture(512,512);d.queue.copyExternalImageToTexture({source:mask},{texture:this.lipMask},[512,512]);
  this.outline=d.createBuffer({size:OUTLINE.length*8,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST});this.resources.push(this.outline);
  this.sourceBoundary=d.createBuffer({size:(SOURCE_SUPPORT_COUNT+2)*8,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST});this.resources.push(this.sourceBoundary);
  const mapping=d.createShaderModule({code:mapShader});
  this.mapPipeline=await d.createRenderPipelineAsync({layout:'auto',vertex:{module:mapping,entryPoint:'vs',buffers:[{arrayStride:16,attributes:[{shaderLocation:0,offset:0,format:'float32x2'},{shaderLocation:1,offset:8,format:'float32x2'}]}]},fragment:{module:mapping,entryPoint:'fs',targets:[{format:'rgba32float'}]}});
  const bg=d.createShaderModule({code:backgroundShader});
  this.backgroundLayout=d.createBindGroupLayout({entries:[{binding:0,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:1,visibility:GPUShaderStage.FRAGMENT,sampler:{}},{binding:2,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}},{binding:3,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:4,visibility:GPUShaderStage.FRAGMENT,texture:{sampleType:'unfilterable-float'}},{binding:5,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'read-only-storage'}},{binding:6,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'read-only-storage'}}]});
  this.background=await d.createRenderPipelineAsync({layout:d.createPipelineLayout({bindGroupLayouts:[this.backgroundLayout]}),vertex:{module:bg,entryPoint:'vs'},fragment:{module:bg,entryPoint:'fs',targets:[{format}]}});
  const mesh=d.createShaderModule({code:meshShader});
  // Float32 identity-map lookup is deliberately unfilterable; shader does bilinear lookup.
  const globalLayout=d.createBindGroupLayout({entries:[
   {binding:0,visibility:GPUShaderStage.VERTEX,texture:{sampleType:'unfilterable-float'}},
   {binding:1,visibility:GPUShaderStage.FRAGMENT,sampler:{}},
   {binding:2,visibility:GPUShaderStage.FRAGMENT,texture:{}},
   {binding:3,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'read-only-storage'}},
   {binding:4,visibility:GPUShaderStage.VERTEX|GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}},
   {binding:5,visibility:GPUShaderStage.FRAGMENT,texture:{}},
   {binding:6,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}},
   {binding:7,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:8,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}}]});
  const primitiveLayout=d.createBindGroupLayout({entries:[{binding:0,visibility:GPUShaderStage.VERTEX,buffer:{type:'read-only-storage'}},{binding:1,visibility:GPUShaderStage.VERTEX,buffer:{type:'read-only-storage'}},{binding:2,visibility:GPUShaderStage.VERTEX|GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}},{binding:3,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:4,visibility:GPUShaderStage.FRAGMENT,texture:{}}]});
  this.globalLayout=globalLayout;
  this.mesh=await d.createRenderPipelineAsync({layout:d.createPipelineLayout({bindGroupLayouts:[globalLayout,primitiveLayout]}),vertex:{module:mesh,entryPoint:'vs'},fragment:{module:mesh,entryPoint:'fs',targets:[{format:'rgba8unorm'}]},primitive:{cullMode:'back',frontFace:'ccw'},depthStencil:{format:'depth24plus',depthWriteEnabled:true,depthCompare:'less'}});
  const captureModule=d.createShaderModule({code:captureShader});
  this.captureLayout=d.createBindGroupLayout({entries:[{binding:0,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:1,visibility:GPUShaderStage.FRAGMENT,sampler:{}},{binding:2,visibility:GPUShaderStage.FRAGMENT,texture:{sampleType:'unfilterable-float'}},{binding:3,visibility:GPUShaderStage.FRAGMENT,texture:{}},{binding:4,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'uniform'}},{binding:6,visibility:GPUShaderStage.FRAGMENT,buffer:{type:'read-only-storage'}}]});
  this.capturePipeline=await d.createRenderPipelineAsync({layout:d.createPipelineLayout({bindGroupLayouts:[this.captureLayout]}),vertex:{module:captureModule,entryPoint:'vs'},fragment:{module:captureModule,entryPoint:'fs',targets:[{format:'rgba8unorm'}]}});
  this.captureInfo=d.createBuffer({size:16,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST});this.resources.push(this.captureInfo);
  this.mapVertices=d.createBuffer({size:471*16,usage:GPUBufferUsage.VERTEX|GPUBufferUsage.COPY_DST});this.resources.push(this.mapVertices);
  const screen=this.buffer(new Float32Array([512,512,0,0]),GPUBufferUsage.UNIFORM);this.mapGroup=d.createBindGroup({layout:this.mapPipeline.getBindGroupLayout(0),entries:[{binding:0,resource:{buffer:screen}}]});
  this.mapTexture=this.texture(512,512,'rgba32float');this.captureMap=this.texture(512,512,'rgba32float');this.patchTexture=this.texture(128,128);
  this.canonical=this.texture(1024,1024);this.dummyInverse=this.texture(1,1,'rgba32float');
  this.indices=this.buffer(new Uint32Array(this.rig.triangles),GPUBufferUsage.INDEX);
  this.primitives=[];
  for(const p of this.rig.primitives){
   if(signal.aborted)throw new DOMException('Stopped','AbortError');
   const v=decode(p.vertices,Float32Array),uv=decode(p.uv,Float32Array),raw=decode(p.morph,Float32Array),vertices=new Float32Array(p.vertex_count*8),morph=new Float32Array(raw.length/3*4);
   for(let i=0;i<p.vertex_count;i++){vertices.set(v.subarray(i*3,i*3+3),i*8);vertices.set(uv.subarray(i*2,i*2+2),i*8+4);}
   for(let i=0;i<raw.length/3;i++)morph.set(raw.subarray(i*3,i*3+3),i*4);
   const vertexBuffer=this.buffer(vertices,GPUBufferUsage.STORAGE),morphBuffer=this.buffer(morph,GPUBufferUsage.STORAGE),indices=this.buffer(decode(p.indices,Uint32Array),GPUBufferUsage.INDEX);
   const params=d.createBuffer({size:304,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST});this.resources.push(params);
   let texture=this.texture(1,1),regionTexture=this.texture(1,1),colourReference=[.65,.35,.08],toothBase=toLinear(.65);d.queue.writeTexture({texture},new Uint8Array([255,255,255,255]),{bytesPerRow:4},[1,1]);d.queue.writeTexture({texture:regionTexture},new Uint8Array([0,0,0,255]),{bytesPerRow:4},[1,1]);
   if(p.texture_png){
    const image=await createImageBitmap(new Blob([decode(p.texture_png,Uint8Array)],{type:'image/png'}));
    try{if(signal.aborted)throw new DOMException('Stopped','AbortError');texture=this.texture(image.width,image.height);d.queue.copyExternalImageToTexture({source:image},{texture},[image.width,image.height]);if(['mouth','bag'].includes(p.role)){
     const canvas=new OffscreenCanvas(image.width,image.height),ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);const pixels=ctx.getImageData(0,0,image.width,image.height).data;
     ctx.clearRect(0,0,image.width,image.height);ctx.fillStyle='white';const triangles=decode(p.indices,Uint32Array);
     for(let t=0;t<triangles.length;t+=3){ctx.beginPath();for(let k=0;k<3;k++){const id=triangles[t+k];ctx[k?'lineTo':'moveTo'](uv[id*2]*(image.width-1)+.5,uv[id*2+1]*(image.height-1)+.5);}ctx.closePath();ctx.fill();}
     const coverage=ctx.getImageData(0,0,image.width,image.height).data;toothBase=toothReference(pixels,coverage);
     const palette=interiorPalette(pixels,coverage,p.role,{width:image.width,teethUMax:this.rig.material_regions?.teeth_u_max??.245});colourReference=palette.reference;regionTexture=this.texture(image.width,image.height);d.queue.writeTexture({texture:regionTexture},palette.mask,{bytesPerRow:image.width*4},[image.width,image.height]);
    }}finally{image.close();}
   }
   const group=d.createBindGroup({layout:primitiveLayout,entries:[{binding:0,resource:{buffer:vertexBuffer}},{binding:1,resource:{buffer:morphBuffer}},{binding:2,resource:{buffer:params}},{binding:3,resource:texture.createView()},{binding:4,resource:regionTexture.createView()}]});
   this.primitives.push({...p,v,raw,indices,params,group,toothBase,colourReference});
  }
  this.realLipIds=[78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95,61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146];
  const zero=new Array(15).fill(0),candidates=[];
  this.primitives.forEach((p,primitive)=>{if(p.role==='opaque')for(let id=0;id<p.vertex_count;id++)candidates.push({primitive,id,neutral:this.projectVertex(primitive,id,zero,1)});});
  this.realLipBindings=this.realLipIds.map(landmark=>{
   const ref=this.rig.reference[landmark];return candidates.map(c=>({...c,distance:Math.hypot(c.neutral[0]-ref[0],c.neutral[1]-ref[1])})).sort((a,b)=>a.distance-b.distance).slice(0,3);
  });
  this.lipBindings=[];
  for(const landmark of [13,14]){
   let best=null;
   this.primitives.forEach((p,primitive)=>{if(!['opaque','skin'].includes(p.role))return;for(let id=0;id<p.vertex_count;id++){
    if(this.lipBindings.some(b=>b.primitive===primitive&&b.id===id))continue;
    const q=this.projectVertex(primitive,id,new Array(15).fill(0),1),distance=Math.hypot(q[0]-this.rig.reference[landmark][0],q[1]-this.rig.reference[landmark][1]);
    if(!best||distance<best.distance)best={primitive,id,distance};
   }});this.lipBindings.push(best);
  }
 }
 clear(){
  this.bank?.reset();
  this.neutral=null;this.neutralTime=null;this.ready=false;this.patchRevision=-1;this.calibrationTextures=0;this.shapes=[];this.toothUniform=null;this.opening=new OpeningProfile();this.openingExamples=[];this.frameOpeningScale=1;this.openingReference=this.reference;this.lastReason='Waiting for eight neutral observations';
  this.inverse?.destroy();this.inverse=null;this.roi=null;
  this.pendingSnapshot?.reject(Error('Scene cleared'));this.pendingSnapshot=null;
  if(this.atlases){const encoder=this.device.createCommandEncoder();for(const texture of [...this.atlases,this.mapTexture]){const pass=encoder.beginRenderPass({colorAttachments:[{view:texture.createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}]});pass.end();}this.device.queue.submit([encoder.finish()]);}
  if(this.source&&this.backgroundLayout)this.rebuildBackground();
 }
 setupSize(width,height){
  if(this.width===width&&this.height===height)return;
  this.width=width;this.height=height;this.canvas.width=width;this.canvas.height=height;this.canvas.style.aspectRatio=`${width}/${height}`;
  if(this.neutral)throw Error('Source dimensions changed; restart to recalibrate');
  this.source?.destroy();this.depth?.destroy();this.atlases?.forEach(t=>t.destroy());
  this.source=this.texture(width,height,'rgba8unorm',GPUTextureUsage.COPY_SRC);
  this.atlases=[this.texture(512,512),this.texture(512,512)];this.atlasIndex=0;this.identity=this.atlases[0];this.depth=this.device.createTexture({size:[1024,1024],format:'depth24plus',usage:GPUTextureUsage.RENDER_ATTACHMENT});this.resources.push(this.depth);
  this.rebuildBackground();
  this.rebuildGlobalGroup();
 }
 rebuildGlobalGroup(){
  this.globalGroup=this.device.createBindGroup({layout:this.globalLayout,entries:[{binding:0,resource:this.mapTexture.createView()},{binding:1,resource:this.sampler},{binding:2,resource:this.identity.createView()},{binding:3,resource:{buffer:this.outline}},{binding:4,resource:{buffer:this.globals}},{binding:5,resource:this.patchTexture.createView()},{binding:6,resource:{buffer:this.materialBuffer}},{binding:7,resource:this.lipMask.createView()},{binding:8,resource:{buffer:this.lightBuffer}}]});
 }
 rebuildBackground(){this.bgGroup=this.device.createBindGroup({layout:this.backgroundLayout,entries:[{binding:0,resource:this.source.createView()},{binding:1,resource:this.sampler},{binding:2,resource:{buffer:this.globals}},{binding:3,resource:this.canonical.createView()},{binding:4,resource:(this.inverse??this.dummyInverse).createView()},{binding:5,resource:{buffer:this.outline}},{binding:6,resource:{buffer:this.sourceBoundary}}]});}
 encodeMap(encoder,texture,points){
  const vertices=new Float32Array(471*4);for(let i=0;i<471;i++)vertices.set([...this.rig.reference[i],...points[i]],i*4);
  this.device.queue.writeBuffer(this.mapVertices,0,vertices);
  const pass=encoder.beginRenderPass({colorAttachments:[{view:texture.createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}]});
  pass.setPipeline(this.mapPipeline);pass.setBindGroup(0,this.mapGroup);pass.setVertexBuffer(0,this.mapVertices);pass.setIndexBuffer(this.indices,'uint32');pass.drawIndexed(this.rig.triangles.length);pass.end();
 }
 buildInverse(){
  const points=OUTLINE.map(i=>this.neutral[i]),x=Math.max(0,Math.floor(Math.min(...points.map(p=>p[0])))-8),y=Math.max(0,Math.floor(Math.min(...points.map(p=>p[1])))-8);
  const w=Math.min(this.width-x,Math.ceil(Math.max(...points.map(p=>p[0])))-x+9),h=Math.min(this.height-y,Math.ceil(Math.max(...points.map(p=>p[1])))-y+9);
  this.roi=[x,y,w,h];this.inverse=this.texture(w,h,'rgba32float');
  const vertices=new Float32Array(471*4);for(let i=0;i<471;i++)vertices.set([...this.neutral[i],...this.rig.reference[i]],i*4);
  const vb=this.buffer(vertices,GPUBufferUsage.VERTEX),ids=new Uint32Array(this.rig.triangles),ib=this.buffer(ids,GPUBufferUsage.INDEX),screen=this.buffer(new Float32Array([w,h,x,y]),GPUBufferUsage.UNIFORM);
  const group=this.device.createBindGroup({layout:this.mapPipeline.getBindGroupLayout(0),entries:[{binding:0,resource:{buffer:screen}}]}),encoder=this.device.createCommandEncoder();
  const pass=encoder.beginRenderPass({colorAttachments:[{view:this.inverse.createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}]});pass.setPipeline(this.mapPipeline);pass.setBindGroup(0,group);pass.setVertexBuffer(0,vb);pass.setIndexBuffer(ib,'uint32');pass.drawIndexed(ids.length);pass.end();this.device.queue.submit([encoder.finish()]);this.rebuildBackground();
 }
 capture(data,history){
  if(!history.current||data.count!==1||!data.calibrationAccepted||this.calibrationTextures>=8)return;
  const current=extendNeck(data.points.map(q=>[q.x*this.width,q.y*this.height]));
  if(!this.neutral){this.neutral=current;this.neutralTime=data.sourceTime;}
  const fit=rigidFit(this.neutral,current),den=fit.a*fit.a+fit.b*fit.b;
  this.shapes.push(current.map(q=>{const x=q[0]-fit.tx,y=q[1]-fit.ty;return [(fit.a*x+fit.b*y)/den,(-fit.b*x+fit.a*y)/den];}));
  this.calibrationTextures++;
  const d=this.device;d.queue.copyExternalImageToTexture({source:data.image},{texture:this.source},[this.width,this.height]);
  let encoder=d.createCommandEncoder();this.encodeMap(encoder,this.captureMap,current);d.queue.submit([encoder.finish()]);
  const inset=Math.max(1.5,Math.hypot(current[61][0]-current[291][0],current[61][1]-current[291][1])*.04);
  const next=1-this.atlasIndex;d.queue.writeBuffer(this.captureInfo,0,new Float32Array([this.width,this.height,1/this.calibrationTextures,inset]));
  const group=d.createBindGroup({layout:this.captureLayout,entries:[{binding:0,resource:this.source.createView()},{binding:1,resource:this.sampler},{binding:2,resource:this.captureMap.createView()},{binding:3,resource:this.atlases[this.atlasIndex].createView()},{binding:4,resource:{buffer:this.captureInfo}},{binding:6,resource:{buffer:this.sourceBoundary}}]});
  encoder=d.createCommandEncoder();const pass=encoder.beginRenderPass({colorAttachments:[{view:this.atlases[next].createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}]});pass.setPipeline(this.capturePipeline);pass.setBindGroup(0,group);pass.draw(3);pass.end();d.queue.submit([encoder.finish()]);this.atlasIndex=next;this.identity=this.atlases[next];
  this.neutral=this.neutral.map((_,i)=>[0,1].map(axis=>{const sorted=this.shapes.map(p=>p[i][axis]).sort((a,b)=>a-b),n=sorted.length;return (sorted[Math.floor((n-1)/2)]+sorted[Math.floor(n/2)])/2;}));
  encoder=d.createCommandEncoder();this.encodeMap(encoder,this.mapTexture,this.neutral);d.queue.submit([encoder.finish()]);
  d.queue.writeBuffer(this.outline,0,new Float32Array(OUTLINE.flatMap(i=>this.neutral[i])));this.rebuildGlobalGroup();
 }
 mapCPU(q){
  const ref=this.rig.reference,tri=this.rig.triangles;
  for(let i=0;i<tri.length;i+=3){
   const ids=tri.slice(i,i+3),a=ref[ids[0]],b=ref[ids[1]],c=ref[ids[2]],dx=q[0]-a[0],dy=q[1]-a[1],det=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);if(Math.abs(det)<1e-6)continue;
   const u=(dx*(c[1]-a[1])-dy*(c[0]-a[0]))/det,v=((b[0]-a[0])*dy-(b[1]-a[1])*dx)/det;
   if(u>=-.002&&v>=-.002&&u+v<=1.002)return [0,1].map(d=>this.neutral[ids[0]][d]*(1-u-v)+this.neutral[ids[1]][d]*u+this.neutral[ids[2]][d]*v);
  }return null;
 }
 projectVertex(primitive,id,values,scale=this.frameOpeningScale??1){
  const p=this.primitives[primitive],v=Array.from(p.v.subarray(id*3,id*3+3));
  let neutralY=v[1];p.cols.forEach((col,k)=>neutralY+=p.raw[(k*p.vertex_count+id)*3+1]*this.rig.offsets[col]);
  p.cols.forEach((col,k)=>{const w=(values[col]??0)+this.rig.offsets[col];for(let d=0;d<3;d++)v[d]+=p.raw[(k*p.vertex_count+id)*3+d]*w;});
  v[1]=neutralY+(v[1]-neutralY)*scale;
  const cam=[v[0]+this.rig.camera.tvec[0],-v[1]+this.rig.camera.tvec[1],-v[2]+this.rig.camera.tvec[2]];
  return [cam[0]/cam[2]*this.rig.camera.focal+256,cam[1]/cam[2]*this.rig.camera.focal+256];
 }
 realMouthTarget(values,personal=false){
  if(!this.neutral)return null;
  let rings=this.realLipBindings.map((bindings,i)=>{
   const ref=this.rig.reference[this.realLipIds[i]],sum=bindings.reduce((s,b)=>s+1/Math.max(.2,b.distance)**2,0);
   return ref.map((v,k)=>v+bindings.reduce((s,b)=>s+(this.projectVertex(b.primitive,b.id,values)[k]-b.neutral[k])/Math.max(.2,b.distance)**2,0)/sum);
  });
  // A closed neutral rig puts upper/lower lip vertices almost on top of each
  // other. Nearest-neighbour displacement alone would bind both contours to
  // the same surface. Use the independently verified upper/lower lip bindings
  // vertically, preserving corner continuity and the neutral reference contours.
  const zero=new Array(15).fill(0),vertical=this.lipBindings.map(b=>this.projectVertex(b.primitive,b.id,values)[1]-this.projectVertex(b.primitive,b.id,zero,1)[1]);
  rings=rings.map((p,i)=>{const j=i%20,t=j<=10?j/10:(20-j)/10,ref=this.rig.reference[this.realLipIds[i]];return [p[0],ref[1]+Math.sin(Math.PI*t)*vertical[j<=10?0:1]];});
  const mapped=rings.map(p=>this.mapCPU(p));if(mapped.some(p=>!p))return null;
  const dx=mapped[30][0]-mapped[20][0],dy=mapped[30][1]-mapped[20][1],width=Math.hypot(dx,dy),gap=((mapped[15][1]-mapped[5][1])*dx-(mapped[15][0]-mapped[5][0])*dy)/(width*width);
  const eye=Math.hypot(this.neutral[263][0]-this.neutral[33][0],this.neutral[263][1]-this.neutral[33][1]);
  const yaw=((this.neutral[1][0]-this.neutral[33][0])*(this.neutral[263][0]-this.neutral[33][0])+(this.neutral[1][1]-this.neutral[33][1])*(this.neutral[263][1]-this.neutral[33][1]))/(eye*eye)-.5;
  if(personal&&this.bank.entries.length){
   const shape=this.bank.shape(),w=Math.hypot(rings[30][0]-rings[20][0],rings[30][1]-rings[20][1]);
   const upper=Math.max(-w*.04,Math.min(w*.04,shape.upper*w-(rings[5][1]-rings[25][1]))),lower=Math.max(-w*.04,Math.min(w*.04,shape.lower*w-(rings[35][1]-rings[15][1])));
   rings=rings.map((p,i)=>{if(i<20)return p;const j=i-20,t=j<=10?j/10:(20-j)/10;return [p[0],p[1]+Math.sin(Math.PI*t)*(j<=10?-upper:lower)];});
  }
  return {rings,gap,roundness:width/eye,yaw};
 }
 measureOpening(values,scale=1){
  if(!this.neutral||this.lipBindings?.some(b=>!b||b.distance>4))return null;
  const points=this.lipBindings.map(b=>this.mapCPU(this.projectVertex(b.primitive,b.id,values,scale)));if(points.some(p=>!p))return null;
  const dx=this.neutral[291][0]-this.neutral[61][0],dy=this.neutral[291][1]-this.neutral[61][1],width=Math.hypot(dx,dy);
  return Math.max(0,((points[1][1]-points[0][1])*dx-(points[1][0]-points[0][0])*dy)/(width*width));
 }
 updateOpening(data,{fitOpening=true,openingTrim=1,repeatable=false,neutralOnly=false}={}){
  if(this.openingReference!==this.reference){this.opening.driverChanged();this.openingExamples=[];this.openingReference=this.reference;}
  this.opening.observe({...data,repeatable});
  const values=(!neutralOnly&&this.reference)?this.reference.frames[Math.min(this.reference.frames.length-1,Math.max(0,Math.round(data.sourceTime*this.reference.fps)))]:new Array(15).fill(0);
  const time=data.observationTime??data.sourceTime;
  if(this.ready){
   const rest=this.measureOpening(new Array(15).fill(0),1),raw=this.measureOpening(values,1),admitted=time-this.opening.lastDriver>=.1;
   if(rest!==null&&raw!==null){
    this.opening.observeDriver(Math.max(0,raw-rest),time);
    if(admitted){
     this.openingExamples.push({values:Array.from(values),gap:Math.max(0,raw-rest)});if(this.openingExamples.length>160)this.openingExamples.shift();
     const ranges=this.opening.ranges(),active=this.openingExamples.filter(e=>e.gap>.04).sort((a,b)=>a.gap-b.gap);
     if(this.opening.source.length>=30&&this.opening.driver.length>=30&&ranges.sourceActive>=8&&active.length>=8){
      const representative=active[Math.floor((active.length-1)*.95)],gap=scale=>Math.max(0,(this.measureOpening(representative.values,scale)??rest)-rest);
      let low=.5,high=2;for(let k=0;k<9;k++){const mid=(low+high)/2;if(gap(mid)<ranges.source)low=mid;else high=mid;}
      this.opening.geometryTarget=(low+high)/2;this.opening.representativeGap=gap(this.opening.autoScale);
     }
    }
   }
  }
  this.frameOpeningScale=this.opening.fit(time,{enabled:fitOpening,trim:openingTrim});return values;
 }
 pose(data,values){
  if(!this.ready||data.count!==1)return {reason:!this.ready?'Calibrating neutral mesh':'Single face required'};
  const points=data.points.map(q=>[q.x*this.width,q.y*this.height]),fit=rigidFit(this.neutral,points);
  const width=Math.hypot(this.neutral[61][0]-this.neutral[291][0],this.neutral[61][1]-this.neutral[291][1])*fit.scale;
  const eye=[points[263][0]-points[33][0],points[263][1]-points[33][1]],nose=((points[1][0]-points[33][0])*eye[0]+(points[1][1]-points[33][1])*eye[1])/(eye[0]**2+eye[1]**2);
  if(width<12||nose<.3||nose>.7||fit.residual>Math.max(1.5,width*.2))return {reason:'Frontal rigid registration required'};
  const transform=q=>[fit.a*q[0]-fit.b*q[1]+fit.tx,fit.b*q[0]+fit.a*q[1]+fit.ty];
  const chin=this.rig.chin_bindings.map(([p,id])=>this.mapCPU(this.projectVertex(p,id,values)));
  if(chin.some(q=>!q))return {reason:'Animated chin outside identity map'};
  const target=transform([0,1].map(d=>chin.reduce((s,q)=>s+q[d],0)/chin.length));
  const vertical=[-fit.b/fit.scale,fit.a/fit.scale],origin=points[2],height=(points[152][0]-origin[0])*vertical[0]+(points[152][1]-origin[1])*vertical[1];
  const displacement=(target[0]-points[152][0])*vertical[0]+(target[1]-points[152][1])*vertical[1];
  if(height<=1||Math.abs(displacement)>width*.35)return {reason:'Jaw displacement exceeds safe bounds'};
  const extent=Math.max(width*.75,Math.abs(displacement)*2.5,2),minJac=Math.min(1,1+Math.min(displacement,0)/height,1-Math.max(displacement,0)*1.5/extent);
  if(minJac<.25)return {reason:'Jaw warp folded'};
  return {fit,width,origin,vertical,height,displacement,center:(points[152][0]-origin[0])*vertical[1]-(points[152][1]-origin[1])*vertical[0]};
 }
 draw(data,{samples,history,applyAppearance=false,neutralOnly=false,materials=null,fitOpening=true,openingTrim=1,repeatable=false,colourMatch=1,textureContrast=.35,materialDiagnostic=false,appearanceMode='palette',collectBank=true}){
  if(this.closed)return false;
  this.setupSize(data.image.width,data.image.height);
  if(this.bank&&(collectBank||appearanceMode!=='palette'))this.bank.observe(data,{repeatable,enabled:collectBank});
  this.currentSupport=data.count===1?sourceSupport(data.points.map(p=>[p.x*this.width,p.y*this.height])):new Array(SOURCE_SUPPORT_COUNT).fill([0,0]);
  const xs=this.currentSupport.map(p=>p[0]),ys=this.currentSupport.map(p=>p[1]),bounds=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
  this.device.queue.writeBuffer(this.sourceBoundary,0,new Float32Array([...this.currentSupport.flat(),...bounds]));this.capture(data,history);
  this.ready=!!this.neutral&&samples>=8;
  if(this.ready&&!this.inverse)this.buildInverse();
  const values=this.updateOpening(data,{fitOpening,openingTrim,repeatable,neutralOnly});
  if(this.inFlight>=2){this.skipped++;return false;}
  this.inFlight++;
  try{
   const d=this.device;
   d.queue.writeBuffer(this.lightBuffer,0,new Float32Array([...(appearanceMode==='personal'&&this.bank?this.bank.baseGain():[1,1,1]),0]));
   const tones=materials?.applied(data.observationTime??data.sourceTime)??{lip:[0,0,0],tooth:[205/255,200/255,190/255],toothValid:false,cavity:[53/255,36/255,29/255],cavityValid:false,tissue:[130/255,65/255,60/255],tissueValid:false};
   d.queue.writeBuffer(this.materialBuffer,0,new Float32Array([...tones.lip,0,...tones.tooth,tones.toothValid?(tones.toothBlend??1):0,...tones.cavity,tones.cavityValid?(tones.cavityBlend??1):0,...tones.tissue,tones.tissueValid?(tones.tissueBlend??1):0]));
   this.toothUniform={hasSourceColour:!!tones.toothValid,targetRGB:tones.tooth.map(v=>Math.round(v*255)),referenceLinearLuma:this.primitives.find(p=>p.role==='mouth')?.toothBase};
   this.lastOpeningMetrics={unscaled:this.measureOpening(values,1),rendered:this.measureOpening(values,this.frameOpeningScale),scale:this.frameOpeningScale};
   const pose=this.pose(data,values),generated=!!pose.fit;
   const g=new Float32Array(32);g.set([this.width,this.height,this.rig.camera.focal,this.rig.camera.tvec[2]],0);
   g.set(generated?[pose.fit.a,pose.fit.b,pose.fit.tx,pose.fit.ty]:[1,0,0,0],4);g.set([...this.rig.camera.tvec.slice(0,2),...(this.roi?.slice(0,2)??[0,0])],8);
   const neutralWidth=this.neutral?Math.hypot(this.neutral[61][0]-this.neutral[291][0],this.neutral[61][1]-this.neutral[291][1]):24;
   g.set([this.width,this.height,Math.max(2,neutralWidth*.08),generated?1:0],12);
   if(generated){g.set([...pose.origin,...pose.vertical],16);g.set([pose.height,pose.displacement,pose.width,pose.center],20);}
   const h=history.reference;if(h){g.set([h.crop.x,h.crop.y,h.crop.w,h.crop.h],24);}
   const revisionTime=history.entries.at(-1)?.observationTime??history.entries.at(-1)?.time??Infinity,observationTime=data.observationTime??data.sourceTime;
   if(history.current&&this.patchRevision!==history.updates&&(history.updates===0||observationTime>revisionTime)){d.queue.writeTexture({texture:this.patchTexture},history.current,{bytesPerRow:128*4},[128,128]);this.patchRevision=history.updates;this.patchActivationTime=revisionTime;}
   g.set([applyAppearance&&this.patchRevision>0&&observationTime>this.patchActivationTime?1:0,OUTLINE.length,...(this.roi?.slice(2)??[0,0])],28);
   d.queue.writeBuffer(this.globals,0,g);d.queue.copyExternalImageToTexture({source:data.image},{texture:this.source},[this.width,this.height]);
   if(this.bank)this.bank.active=[];
   const encoder=d.createCommandEncoder(),target=this.context.getCurrentTexture(),view=target.createView();
   if(generated){
    const pass=encoder.beginRenderPass({colorAttachments:[{view:this.canonical.createView(),clearValue:{r:0,g:0,b:0,a:0},loadOp:'clear',storeOp:'store'}],depthStencilAttachment:{view:this.depth.createView(),depthClearValue:1,depthLoadOp:'clear',depthStoreOp:'discard'}});
    pass.setPipeline(this.mesh);pass.setBindGroup(0,this.globalGroup);
    for(const p of this.primitives){const params=new Float32Array(76);params.set([p.cols.length,p.vertex_count,p.role==='mouth'?1:['skin','opaque'].includes(p.role)?2:0,p.toothBase]);params.set([this.frameOpeningScale,colourMatch,textureContrast,materialDiagnostic?1:0],68);params.set([...p.colourReference,0],72);p.cols.forEach((col,k)=>{params[4+k]=values[col]+this.rig.offsets[col];params[36+k]=this.rig.offsets[col];});d.queue.writeBuffer(p.params,0,params);pass.setBindGroup(1,p.group);pass.setIndexBuffer(p.indices,'uint32');pass.drawIndexed(p.index_count);}
    pass.end();this.generated++;this.lastReason='Generated mesh composited';
    if(this.bank?.gpu&&appearanceMode!=='palette'&&!materialDiagnostic){
     const target=this.realMouthTarget(values,appearanceMode==='personal');
     if(target){const selection=this.bank.select(target,data.observationTime??data.sourceTime,appearanceMode==='nearest'?'nearest':'blend');
      const points=this.bank.makePoints(target.rings);this.bank.lastTarget={gap:target.gap,roundness:target.roundness,yaw:target.yaw};
      if(this.bank.gpu.draw(encoder,this.canonical,selection,points,{lighting:appearanceMode==='personal'}))this.lastReason='Real mouth imagery composited · '+appearanceMode;
     }else this.bank.fallback++;
    }
   }else{this.original++;this.lastReason=pose.reason;this.reasons[pose.reason]=(this.reasons[pose.reason]||0)+1;}
   const background=encoder.beginRenderPass({colorAttachments:[{view,clearValue:{r:0,g:0,b:0,a:1},loadOp:'clear',storeOp:'store'}]});background.setPipeline(this.background);background.setBindGroup(0,this.bgGroup);background.draw(3);background.end();
   this.frames++;this.lastSourceTime=data.sourceTime;this.lastPose=generated?pose:null;
   if(this.pendingSnapshot)this.encodeSnapshot(encoder,target,data);
   d.queue.submit([encoder.finish()]);d.queue.onSubmittedWorkDone().catch(()=>{}).finally(()=>this.inFlight--);
   return true;
  }catch(error){this.inFlight--;throw error;}
 }
 snapshot(){if(this.closed)return Promise.reject(Error('Mouth renderer stopped'));if(this.pendingSnapshot)return Promise.reject(Error('Snapshot already requested'));return new Promise((resolve,reject)=>{this.pendingSnapshot={resolve,reject};});}
 encodeSnapshot(encoder,target,data){
  const task=this.pendingSnapshot;this.pendingSnapshot=null;const bytesPerRow=Math.ceil(this.width*4/256)*256;
  const buffers=[target,this.source].map(texture=>{const b=this.device.createBuffer({size:bytesPerRow*this.height,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});encoder.copyTextureToBuffer({texture},{buffer:b,bytesPerRow},[this.width,this.height]);return b;});
  const width=this.width,height=this.height,format=navigator.gpu.getPreferredCanvasFormat(),generated=!!this.lastPose,support=this.currentSupport.map(p=>[...p]),opening={...this.lastOpeningMetrics};
  queueMicrotask(async()=>{
   try{const out=[];for(let k=0;k<buffers.length;k++){const b=buffers[k];await b.mapAsync(GPUMapMode.READ);const raw=new Uint8Array(b.getMappedRange()),pixels=new Uint8ClampedArray(width*height*4);for(let y=0;y<height;y++)pixels.set(raw.subarray(y*bytesPerRow,y*bytesPerRow+width*4),y*width*4);if(k===0&&format.startsWith('bgra'))for(let i=0;i<pixels.length;i+=4)[pixels[i],pixels[i+2]]=[pixels[i+2],pixels[i]];const c=document.createElement('canvas');c.width=width;c.height=height;c.getContext('2d').putImageData(new ImageData(pixels,width,height),0,0);out.push(c.toDataURL('image/png'));b.unmap();}task.resolve({output:out[0],source:out[1],sourceTime:data.sourceTime,generated,support,opening});}
   catch(error){task.reject(error);}finally{buffers.forEach(b=>b.destroy());}
  });
 }
 summary(){return {mode:this.referenceMode?'browser composite with cached reference articulation':'browser composite with neutral articulation',renderedFrames:this.frames,generatedFrames:this.generated,originalFrames:this.original,gpuBusySkips:this.skipped,ready:this.ready,baselineSourceTime:this.neutralTime,calibrationTextures:this.calibrationTextures,realMouth:this.bank?.summary(),toothMaterial:this.toothUniform,opening:this.opening.summary(),lastSourceTime:this.lastSourceTime,lastReason:this.lastReason,rejections:{...this.reasons},identity:'Local median landmark fit and averaged canonical neutral texture atlas',a2cInference:false,perceptualParity:'not established'};}
 close(){if(this.closed)return;this.closed=true;this.bank?.close();this.pendingSnapshot?.reject(Error('Stopped before snapshot'));this.pendingSnapshot=null;for(const r of this.resources)r.destroy();this.resources=[];this.reference=null;}
}
