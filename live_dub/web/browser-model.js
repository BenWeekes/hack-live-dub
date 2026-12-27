import {audioMelColumns,melWindow} from './browser-audio.js';
const ORT='https://cdn.jsdelivr.net/npm/onnxruntime-web@1.22.0/dist/';
function stats(a){const v=[...a].sort((x,y)=>x-y);return {count:v.length,p50_ms:v[Math.floor((v.length-1)*.5)],p95_ms:v[Math.floor((v.length-1)*.95)],max_ms:v.at(-1),over40ms:v.filter(x=>x>40).length};}
// Audio decoding/resampling needs Web Audio on the window. Inference and FFT own a worker.
export function runModelTest({model,audio,backend},receive){
  const worker=new Worker(new URL('./browser-model.js',import.meta.url),{type:'module'});
  let stopped=false;const terminate=worker.terminate.bind(worker);worker.terminate=()=>{stopped=true;terminate();};
  worker.onmessage=({data})=>receive(data);
  worker.onerror=()=>{if(!stopped)receive({type:'error',error:'Model worker failed; inspect local console for module/runtime details.'});};
  (async()=>{
    if(model.size>128*1024*1024||audio.size>50*1024*1024)throw new Error('Test limits: model 128 MiB, audio file 50 MiB');
    const t=performance.now(),decoder=new OfflineAudioContext(1,1,16000);
    const decoded=await decoder.decodeAudioData(await audio.arrayBuffer());
    if(stopped)return;
    const length=Math.min(decoded.length,Math.floor(5*decoded.sampleRate));
    const offline=new OfflineAudioContext(1,Math.ceil(length*16000/decoded.sampleRate),16000);
    const buffer=offline.createBuffer(decoded.numberOfChannels,length,decoded.sampleRate);
    for(let c=0;c<decoded.numberOfChannels;c++)buffer.copyToChannel(decoded.getChannelData(c).subarray(0,length),c);
    const source=offline.createBufferSource();source.buffer=buffer;source.connect(offline.destination);source.start();
    const rendered=await offline.startRendering();if(stopped)return;
    const samples=rendered.getChannelData(0).slice();
    worker.postMessage({type:'run',model,backend,samples,decode_ms:performance.now()-t},[samples.buffer]);
  })().catch(error=>{if(!stopped)receive({type:'error',error:String(error.message).slice(0,300)});});
  return worker;
}
if(typeof document==='undefined')self.onmessage=async({data})=>{
  if(data.type!=='run')return;
  let session;
  try{
    self.postMessage({type:'progress',message:'Loading ONNX Runtime Web 1.22.0…'});
    const ort=await import(ORT+'ort.webgpu.bundle.min.mjs');
    ort.env.wasm.wasmPaths=ORT;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
    const bytes=new Uint8Array(await data.model.arrayBuffer()),isOrt=String.fromCharCode(...bytes.slice(4,8))==='ORTM';
    const start=performance.now();
    session=await ort.InferenceSession.create(bytes,{executionProviders:[data.backend],
      ...(isOrt?{extra:{session:{load_model_format:'ORT'}}}:{})});
    const init=performance.now()-start;
    if(!session.inputNames.includes('mel_input')||!session.inputNames.includes('prev_blendshapes'))throw new Error('Not an A2C.5.2 model: expected mel_input and prev_blendshapes');
    const front=performance.now(),cols=audioMelColumns(data.samples),frontend=performance.now()-front;
    const timings=[],outputs=[];let previous=new ort.Tensor('float32',new Float32Array(11),[1,11]),first=null;
    for(let index=0;index<125;index++){
      const mel=melWindow(cols,index);if(!mel)break;
      const input=new ort.Tensor('float32',mel,[1,1,64,60]),t=performance.now();
      const result=await session.run({mel_input:input,prev_blendshapes:previous});
      const y=result[session.outputNames[0]];
      const values=Float32Array.from(await y.getData());
      if(values.length!==11||values.some(x=>!Number.isFinite(x)))throw new Error('Invalid A2C output; expected 11 finite coefficients');
      const elapsed=performance.now()-t;if(index===0)first=elapsed;else timings.push(elapsed);
      previous.dispose();input.dispose();for(const value of Object.values(result))value.dispose();
      previous=new ort.Tensor('float32',values,[1,11]);outputs.push([...values]);
      if(index%25===0)self.postMessage({type:'progress',message:'Recurrent real-audio inference: '+(index+1)+' marks'});
    }
    previous.dispose();if(!outputs.length)throw new Error('Audio too short for the 136 ms lookahead');
    self.postMessage({type:'done',report:{runtime:'onnxruntime-web 1.22.0',requestedBackend:data.backend,
      backendFallback:'No alternative execution provider configured; per-operator placement not inspected',format:isOrt?'ORT':'ONNX',
      audioSamples:data.samples.length,sampleRate:16000,audioDecodeResample_ms:data.decode_ms,
      resampler:'Web Audio; native soxr parity is not established',modelInit_ms:init,melFrontend_ms:frontend,
      firstInference_ms:first,recurrent:stats(timings.length?timings:[first]),marks:outputs.length,
      coefficientRange:[Math.min(...outputs.flat()),Math.max(...outputs.flat())],
      scheduledAt25Hz:false,renderedMouth:false,notes:'Sequential offline microbenchmark; excludes sustained live concurrency, clock alignment and compositing.'}});
  }catch(error){self.postMessage({type:'error',error:String(error.message).slice(0,350)});}
  finally{await session?.release();}
};
