// Source appearance evidence, independent of translated articulation. Colour only.
const OUTER=[61,40,37,0,267,270,291,321,314,17,84,91];
const INNER=[78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95];
export const MATERIAL_LABELS={lip:'Lips · exterior',teeth:'Teeth · colour only',cavity:'Mouth cavity',tissue:'Pink oral tissue'};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const luminance=c=>.2126*c[0]+.7152*c[1]+.0722*c[2];
const median=a=>{const s=[...a].sort((x,y)=>x-y);return s[Math.floor(s.length/2)];};
const rgbMedian=colours=>[0,1,2].map(c=>median(colours.map(v=>v[c])));
function inside(x,y,polygon){let yes=false;for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){const a=polygon[i],b=polygon[j];if((a.y>y)!==(b.y>y)&&x<(b.x-a.x)*(y-a.y)/(b.y-a.y)+a.x)yes=!yes;}return yes;}
export function classifyMouth(pixels,width,height,outer,inner){
 const lips=[],oral=[];let detail=0;
 const top=Math.min(...inner.map(p=>p.y)),bottom=Math.max(...inner.map(p=>p.y));
 for(let y=1;y<height-1;y++)for(let x=1;x<width-1;x++){
  if(!inside(x,y,outer))continue;
  const i=(y*width+x)*4,c=Array.from(pixels.subarray(i,i+3)),l=luminance(c);if(l<8||l>245)continue;
  detail+=Math.abs(l-luminance(pixels.subarray(i-4,i-1)));
  if(inside(x,y,inner))oral.push({c,l,y});else lips.push(c);
 }
 const regions={};if(lips.length>=20)regions.lip={rgb:rgbMedian(lips),pixels:lips.length};
 if(oral.length>=24&&bottom-top>=4){
  const sorted=oral.map(p=>p.l).sort((a,b)=>a-b),threshold=median(sorted),darkQuartile=sorted[Math.floor(sorted.length*.25)];
  // Teeth under warm/shaded source light need not be white. Look for a brighter,
  // less-red oral band relative to the cavity, not an absolute white cutoff.
  // Include lower teeth: the reference speaker often exposes those before uppers.
  const isTooth=p=>p.l>Math.max(70,darkQuartile+20)&&p.y>top+(bottom-top)*.05&&p.y<top+(bottom-top)*.95&&p.c[0]<p.c[1]*1.5&&p.c[2]>p.c[1]*.65&&(Math.max(...p.c)-Math.min(...p.c))/Math.max(...p.c)<.45;
  const teeth=oral.filter(isTooth).map(p=>p.c);
  const cavity=oral.filter(p=>!isTooth(p)&&p.l<=Math.min(100,threshold)&&p.y>top+1&&p.y<bottom-1).map(p=>p.c);
  const tissue=oral.filter(p=>!isTooth(p)&&p.y>top+(bottom-top)*.45&&p.l>30&&p.l<170&&p.c[0]>p.c[1]*1.5&&p.c[0]-p.c[1]>15).map(p=>p.c);
  for(const [name,colours] of [['teeth',teeth],['cavity',cavity],['tissue',tissue]])if(colours.length>=10)regions[name]={rgb:rgbMedian(colours),pixels:colours.length};
 }
 return {regions,detail:detail/Math.max(1,lips.length+oral.length)};
}
export class MouthMaterials{
 constructor(){this.reset();}
 reset(){this.renderKey=null;this.mode='best';this.best={};this.means={};this.entries=[];this.seen=new Set();this.rejected={};this.observations=0;this.revision=0;this.lastAttempt=-Infinity;this.lastReason='Waiting for source mouth observations';this.baselines=[];this.lastActivation=-Infinity;this.previous=null;}
 reject(reason){this.lastReason=reason;this.rejected[reason]=(this.rejected[reason]||0)+1;}
 observe(data,{enabled=true,calibrationAccepted=false,repeatable=false,reason=null}={}){
  if(!enabled)return;const t=data.observationTime??data.sourceTime;
  if(t-this.lastAttempt<.5)return;this.lastAttempt=t;
  if(data.count!==1){this.reject('Single visible face required');return;}
  if(['moving','turned face','face clipped'].includes(reason)){this.reject(reason);return;}
  const p=data.points,image=data.image,w=image.width,h=image.height;
  const nativeWidth=Math.hypot((p[61].x-p[291].x)*w,(p[61].y-p[291].y)*h);
  if(nativeWidth<32){this.reject('Mouth needs at least 32 source pixels');return;}
  const eye=[p[263].x-p[33].x,(p[263].y-p[33].y)*h/w],nose=[p[1].x-p[33].x,(p[1].y-p[33].y)*h/w],frontal=(eye[0]*nose[0]+eye[1]*nose[1])/(eye[0]**2+eye[1]**2);
  if(frontal<.3||frontal>.7){this.reject('Frontal mouth required');return;}
  const key=repeatable?Math.round(data.sourceTime*30):null;
  if(key!==null&&this.seen.has(key)){this.reject('Repeated clip frame · no new evidence');return;}
  const cw=nativeWidth*1.5,ch=cw*.75,cx=(p[61].x+p[291].x)*w/2,cy=(p[13].y+p[14].y)*h/2,x=cx-cw/2,y=cy-ch/2;
  if(x<0||y<0||x+cw>w||y+ch>h){this.reject('Mouth crop clipped');return;}
  const canvas=this.canvas??=Object.assign(document.createElement('canvas'),{width:128,height:96}),ctx=canvas.getContext('2d',{willReadFrequently:true});
  ctx.drawImage(image,x,y,cw,ch,0,0,128,96);
  const point=i=>({x:(p[i].x*w-x)*128/cw,y:(p[i].y*h-y)*96/ch});
  const result=classifyMouth(ctx.getImageData(0,0,128,96).data,128,96,OUTER.map(point),INNER.map(point));
  if(result.detail<.8){this.reject('Mouth observation too soft');return;}
  if(!Object.keys(result.regions).length){this.reject('No reliable colour region visible');return;}
  if(key!==null){this.seen.add(key);if(this.seen.size>2048)this.seen.delete(this.seen.values().next().value);}
  const gap=Math.hypot((p[13].x-p[14].x)*w,(p[13].y-p[14].y)*h)/nativeWidth;
  if(calibrationAccepted&&result.regions.lip&&this.baselines.length<8)this.baselines.push(result.regions.lip.rgb);
  const entry={time:data.sourceTime,loop:data.loopId??0,observationTime:t,nativeWidth,gap,detail:result.detail,regions:result.regions,image:canvas.toDataURL('image/jpeg',.88)};
  this.previous={best:this.tones('best'),average:this.tones('average')};let used=false;
  for(const [name,region] of Object.entries(result.regions)){
   const score=Math.sqrt(region.pixels)*Math.min(result.detail,15)*Math.log1p(nativeWidth);
   if(!this.best[name]||score>this.best[name].score*1.025)this.best[name]={...entry,score,region:name,rgb:region.rgb};
   if(score>=(this.best[name]?.score??score)*.65){const old=this.means[name]??region.rgb;this.means[name]=old.map((v,i)=>v+.15*clamp(region.rgb[i]-v,-12,12));used=true;}
  }
  this.entries.push(entry);if(this.entries.length>18)this.entries.shift();this.observations++;
  if(used){this.revision++;this.lastActivation=t;}
  this.lastReason='Visible source colours sampled · no anatomy reconstruction';
 }
 tones(mode=this.mode){
  const baseline=this.baselines.length?rgbMedian(this.baselines):this.means.lip;
  const lip=this.means.lip&&baseline?this.means.lip.map((v,i)=>clamp(v-baseline[i],-10,10)/255):[0,0,0];
  const colour=(name,fallback)=>((mode==='best'?this.best[name]?.rgb:null)??this.means[name]??fallback).map(v=>clamp(v,8,245)/255);
  const tooth=colour('teeth',[205,200,190]),cavity=colour('cavity',[53,36,29]),tissue=colour('tissue',[130,65,60]);
  return {lip,tooth,toothValid:!!this.means.teeth,cavity,cavityValid:!!this.means.cavity,tissue,tissueValid:!!this.means.tissue};
 }
 applied(time){
  const old=this.previous?.[this.mode]??{lip:[0,0,0],tooth:[205/255,200/255,190/255],toothValid:false,cavity:[53/255,36/255,29/255],cavityValid:false,tissue:[130/255,65/255,60/255],tissueValid:false};
  if(time<=this.lastActivation)return old;const current=this.tones(),blend=clamp((time-this.lastActivation)/.35,0,1);if(blend>=1)return current;
  const result={...current};for(const key of ['lip','tooth','cavity','tissue']){
   result[key]=old[key].map((v,i)=>v+(current[key][i]-v)*blend);
   if(key!=='lip'&&!old[key+'Valid']){result[key]=current[key];result[key+'Blend']=blend;}
  }return result;
 }
 summary(){return {mode:'Source mouth colour estimates; existing geometry retained',observations:this.observations,revision:this.revision,storedObservations:this.entries.length,best:Object.fromEntries(Object.entries(this.best).map(([name,{image,...entry}])=>[name,entry])),tones:this.tones(),rejected:{...this.rejected},lastReason:this.lastReason,teethGeometryTracked:false};}
 render(){
  const root=document.getElementById('materialCards');if(!root)return;
  document.getElementById('materialState').textContent=`${this.observations} unique observations · ${this.revision} colour estimates. ${this.lastReason}`;
  const key=this.observations+':'+this.revision+':'+this.mode;if(this.renderKey===key)return;this.renderKey=key;
  root.replaceChildren(...Object.entries(MATERIAL_LABELS).map(([name,label])=>{
   const card=document.createElement('figure'),title=document.createElement('figcaption');title.textContent=label;card.append(title);const best=this.best[name];
   if(best){const img=new Image();img.src=best.image;img.alt=label+' source observation';card.append(img);const text=document.createElement('p');text.textContent=`Source ${best.time.toFixed(2)}s · ${best.nativeWidth.toFixed(0)}px mouth · best RGB ${best.rgb.map(Math.round).join(', ')}`;card.append(text);const swatch=document.createElement('div');swatch.className='colourSwatch';swatch.style.backgroundColor=`rgb(${best.rgb.join(',')})`;card.append(swatch);if(name!=='lip'){const estimate=this.tones()[{teeth:'tooth',cavity:'cavity',tissue:'tissue'}[name]].map(v=>Math.round(v*255)),label=document.createElement('p');label.textContent='Renderer target RGB '+estimate.join(', ');card.append(label);const applied=document.createElement('div');applied.className='colourSwatch';applied.style.backgroundColor=`rgb(${estimate.join(',')})`;card.append(applied);}}
   else{const text=document.createElement('p');text.textContent='Waiting for a clear visible sample';card.append(text);}return card;
  }));
  document.getElementById('materialHistory').replaceChildren(...this.entries.map(e=>{const item=document.createElement('figure'),img=new Image();img.src=e.image;img.alt='Source mouth observation';const caption=document.createElement('figcaption');caption.textContent=`${e.time.toFixed(2)}s · ${Object.keys(e.regions).join(', ')}`;item.append(img,caption);return item;}));
 }
}
