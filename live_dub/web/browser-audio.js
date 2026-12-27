// Local A2C.5.2 frontend. No browser audio output and no provider requests.
const N=512,HOP=160,BANDS=64;
function hzMel(f){return f>=1000?15+Math.log(f/1000)/(Math.log(6.4)/27):f/(200/3);}
function melHz(m){return m>=15?1000*Math.exp((Math.log(6.4)/27)*(m-15)):m*(200/3);}
const edges=Array.from({length:66},(_,i)=>melHz(hzMel(55)+(hzMel(7600)-hzMel(55))*i/65));
const filters=Array.from({length:BANDS},(_,m)=>Float32Array.from({length:257},(_,k)=>{
  // Match native float32 rounding before and after Slaney area normalization.
  const triangle=Math.fround(Math.max(0,Math.min((k*16000/N-edges[m])/(edges[m+1]-edges[m]),(edges[m+2]-k*16000/N)/(edges[m+2]-edges[m+1]))));
  return triangle*2/(edges[m+2]-edges[m]);
}));
function magnitude(frame){
  const real=Float64Array.from(frame,(x,i)=>x*(.5-.5*Math.cos(2*Math.PI*i/N))),imag=new Float64Array(N);
  for(let i=1,j=0;i<N;i++){
    let bit=N>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;
    if(i<j)[real[i],real[j]]=[real[j],real[i]];
  }
  for(let len=2;len<=N;len*=2){
    for(let start=0;start<N;start+=len)for(let j=0;j<len/2;j++){
      const angle=-2*Math.PI*j/len,co=Math.cos(angle),si=Math.sin(angle),a=start+j,b=a+len/2;
      const tr=real[b]*co-imag[b]*si,ti=real[b]*si+imag[b]*co;
      real[b]=real[a]-tr;imag[b]=imag[a]-ti;real[a]+=tr;imag[a]+=ti;
    }
  }
  return Float64Array.from({length:257},(_,i)=>Math.hypot(real[i],imag[i]));
}
export function audioMelColumns(samples){
  const emphasized=new Float64Array(samples.length+256);
  let prev=0;for(let i=0;i<samples.length;i++){const x=samples[i];emphasized[256+i]=x-.97*prev;prev=x;}
  const cols=[];
  for(let start=0;start+N<emphasized.length;start+=HOP){
    const spec=magnitude(emphasized.subarray(start,start+N));
    cols.push(Float32Array.from(filters,filter=>{
      let energy=0;for(let i=0;i<257;i++)energy+=filter[i]*spec[i];
      const db=20*Math.log10(Math.max(1e-5,energy))-20;
      return Math.max(-4,Math.min(4,8*(db+100)/100-4));
    }));
  }
  return cols;
}
export function melWindow(cols,index){
  const start=(index-12)*4;
  // Native stream requires the column at start+60 to exist before releasing a mark.
  if(start+60>=cols.length)return null;
  const out=new Float32Array(64*60);
  for(let m=0;m<64;m++)for(let c=0;c<60;c++)out[m*60+c]=cols[Math.max(0,start+c)][m];
  return out;
}
