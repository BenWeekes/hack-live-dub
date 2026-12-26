'use strict';
if(!['127.0.0.1','localhost'].includes(location.hostname))throw Error('This client-asset experiment is loopback-only');
// Local-only render replay. Reference assets are not served by the live controller.
const vertex=`#version 300 es
precision highp float;precision highp int;
layout(location=0) in vec3 position;layout(location=1) in vec2 uv;
uniform sampler2D morph;uniform float weights[32];uniform int count,rows,stride;
uniform float focal;uniform vec3 tv;uniform mat3 rotation;uniform vec2 resolution,planes;out vec2 texuv;
void main(){vec3 p=position;for(int k=0;k<32;k++){if(k>=count)break;
 p+=weights[k]*texelFetch(morph,ivec2(gl_VertexID%stride,k*rows+gl_VertexID/stride),0).xyz;}
 vec3 c=rotation*p+tv;float z=max(c.z,0.000001);
 float px=focal*c.x+resolution.x*.5*z,py=focal*c.y+resolution.y*.5*z;
 gl_Position=vec4(2.0*px/resolution.x-z,z-2.0*py/resolution.y,(planes.y+planes.x)/(planes.y-planes.x)*z-2.0*planes.x*planes.y/(planes.y-planes.x),z);texuv=uv;}`;
const fragment=`#version 300 es
precision highp float;uniform sampler2D colour;uniform vec2 size;uniform int mouth;
uniform vec3 highlightGain,shadowFill;
in vec2 texuv;out vec4 pixel;
vec3 dec(vec3 c){return mix(c/12.92,pow((c+0.055)/1.055,vec3(2.4)),step(vec3(0.04045),c));}
vec3 enc(vec3 c){c=clamp(c,0.0,1.0);return mix(c*12.92,1.055*pow(c,vec3(1.0/2.4))-0.055,step(vec3(0.0031308),c));}
void main(){vec3 c=texture(colour,(texuv*(size-1.0)+0.5)/size).rgb;
 if(mouth==1){float m=max(c.r,max(c.g,c.b));float h=smoothstep(0.35,0.80,m),s=1.0-smoothstep(0.08,0.42,m);
 c=enc(dec(c)*mix(vec3(1),highlightGain,h)+shadowFill*s);}pixel=vec4(c,1);}`;
const decode=(value,Type)=>{const bytes=Uint8Array.from(atob(value),c=>c.charCodeAt(0));return new Type(bytes.buffer);};
class RigReplay {
 constructor(canvas,pack){
  this.canvas=canvas;this.pack=pack;this.gl=canvas.getContext('webgl2',{alpha:false,antialias:false,preserveDrawingBuffer:true});
  const gl=this.gl;if(!gl)throw Error('WebGL2 unavailable');this.resources=[];this.shaders=[];this.stopped=false;
  try{
  const shader=(kind,code)=>{const s=gl.createShader(kind);this.shaders.push(s);gl.shaderSource(s,code);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
  const vs=shader(gl.VERTEX_SHADER,vertex),fs=shader(gl.FRAGMENT_SHADER,fragment);
  this.program=gl.createProgram();gl.attachShader(this.program,vs);gl.attachShader(this.program,fs);gl.linkProgram(this.program);
  gl.deleteShader(vs);gl.deleteShader(fs);this.shaders=[];if(!gl.getProgramParameter(this.program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(this.program));
  this.uniform={};for(const name of ['morph','colour','weights','count','rows','stride','focal','tv','size','mouth','rotation','resolution','planes','highlightGain','shadowFill'])this.uniform[name]=gl.getUniformLocation(this.program,name);
  gl.useProgram(this.program);gl.uniform1i(this.uniform.morph,1);gl.uniform1i(this.uniform.colour,0);
  gl.uniform1f(this.uniform.focal,pack.camera.focal);gl.uniform3fv(this.uniform.tv,pack.camera.tvec);
  gl.uniformMatrix3fv(this.uniform.rotation,false,pack.camera.rotation);gl.uniform2fv(this.uniform.resolution,pack.camera.size);gl.uniform2fv(this.uniform.planes,pack.camera.planes);
  gl.uniform3fv(this.uniform.highlightGain,pack.shading.highlight_rgb);gl.uniform3fv(this.uniform.shadowFill,pack.shading.shadow_rgb);
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.enable(gl.CULL_FACE);gl.cullFace(gl.BACK);gl.frontFace(gl.CCW);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
  this.primitives=pack.primitives.map(p=>{
   const limit=gl.getParameter(gl.MAX_TEXTURE_SIZE);
   if(p.cols.length>32||p.cols.length<1||p.texture.width>limit||p.texture.height>limit)throw Error('Replay exceeds WebGL texture/morph limits');
   const vao=gl.createVertexArray();gl.bindVertexArray(vao);this.resources.push(['vao',vao]);
   for(const [location,data,size] of [[0,decode(p.vertices,Float32Array),3],[1,decode(p.uv,Float32Array),2]]){
    const b=gl.createBuffer();this.resources.push(['buffer',b]);gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);gl.enableVertexAttribArray(location);gl.vertexAttribPointer(location,size,gl.FLOAT,false,0,0);}
   const ib=gl.createBuffer();this.resources.push(['buffer',ib]);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,decode(p.indices,Uint32Array),gl.STATIC_DRAW);
   const texture=(unit,internal,w,h,format,type,data)=>{const t=gl.createTexture();this.resources.push(['texture',t]);gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,t);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,type===gl.FLOAT?gl.NEAREST:gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,type===gl.FLOAT?gl.NEAREST:gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,internal,w,h,0,format,type,data);return t;};
   const colour=texture(0,gl.RGB8,p.texture.width,p.texture.height,gl.RGB,gl.UNSIGNED_BYTE,decode(p.texture.pixels,Uint8Array));
   const stride=Math.min(2048,gl.getParameter(gl.MAX_TEXTURE_SIZE)),rows=Math.ceil(p.vertex_count/stride);
   if(rows*p.cols.length>limit)throw Error('Replay morph texture is too tall');
   const raw=decode(p.morph,Float32Array),packed=new Float32Array(stride*rows*p.cols.length*3);
   for(let k=0;k<p.cols.length;k++)packed.set(raw.subarray(k*p.vertex_count*3,(k+1)*p.vertex_count*3),k*stride*rows*3);
   const morph=texture(1,gl.RGB32F,stride,rows*p.cols.length,gl.RGB,gl.FLOAT,packed);
   return {...p,vao,colour,morph,stride,rows};
  });
  if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL resource initialization failed');
  }catch(error){this.close();throw error;}
 }
 render(frame){if(this.stopped)return;const gl=this.gl;this.frame=Math.max(0,Math.min(this.pack.frames.length-1,frame));
  gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(this.program);
  for(const p of this.primitives){const weights=new Float32Array(32);p.cols.forEach((col,k)=>weights[k]=this.pack.frames[this.frame][col]+this.pack.offsets[col]);
   gl.uniform1fv(this.uniform.weights,weights);gl.uniform1i(this.uniform.count,p.cols.length);gl.uniform1i(this.uniform.rows,p.rows);gl.uniform1i(this.uniform.stride,p.stride);
   gl.uniform2f(this.uniform.size,p.texture.width,p.texture.height);gl.uniform1i(this.uniform.mouth,p.role==='mouth'?1:0);
   gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,p.colour);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,p.morph);gl.bindVertexArray(p.vao);gl.drawElements(gl.TRIANGLES,p.index_count,gl.UNSIGNED_INT,0);}
  if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL render failed');if(this.captureTrack?.requestFrame)this.captureTrack.requestFrame();
 }
 capture(){this.captureStream=this.canvas.captureStream(0);this.captureTrack=this.captureStream.getVideoTracks()[0];return this.captureStream;}
 close(){if(this.stopped)return;this.stopped=true;this.captureStream?.getTracks().forEach(t=>t.stop());
  const gl=this.gl;gl.useProgram(null);gl.bindVertexArray(null);for(const [type,resource] of this.resources){if(type==='vao')gl.deleteVertexArray(resource);else if(type==='texture')gl.deleteTexture(resource);else gl.deleteBuffer(resource);}for(const shader of this.shaders)gl.deleteShader(shader);this.shaders=[];if(this.program)gl.deleteProgram(this.program);if(!gl.isContextLost()){gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);}this.resources=[];this.primitives=[];this.pack=null;
 }
}
window.RigReplay=RigReplay;
const start=document.querySelector('#start'),stop=document.querySelector('#stop'),source=document.querySelector('#source'),canvas=document.querySelector('#rig'),status=document.querySelector('#status');
let rig=null,callback=null,abort=null,generation=0,mediaURL=null;
function halt(message='Stopped. GPU resources and capture tracks released.'){
 generation++;abort?.abort();abort=null;if(callback!==null){source.cancelVideoFrameCallback(callback);callback=null;}source.pause();source.removeAttribute('src');source.load();rig?.close();rig=null;window.activeRig=null;start.disabled=false;stop.disabled=true;status.textContent=message;
 if(mediaURL){URL.revokeObjectURL(mediaURL);mediaURL=null;}
}
start.addEventListener('click',async()=>{const token=++generation;start.disabled=true;stop.disabled=false;abort=new AbortController();
 try{if(!source.requestVideoFrameCallback)throw Error('requestVideoFrameCallback unavailable');status.textContent='Loading local replay bundle…';
 const [hashResponse,response]=await Promise.all([fetch('bundle-sha256.json',{signal:abort.signal}),fetch('bundle.json',{signal:abort.signal})]);
 if(!hashResponse.ok||!response.ok)throw Error('Local bundle unavailable');const expected=await hashResponse.json(),bytes=await response.arrayBuffer();
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');if(digest!==expected.sha256)throw Error('Bundle integrity mismatch');if(token!==generation)return;
 const pack=JSON.parse(new TextDecoder().decode(bytes));
 const mediaResponse=await fetch('source-fr.mp4',{signal:abort.signal});if(!mediaResponse.ok)throw Error('Replay media unavailable');
 const media=await mediaResponse.arrayBuffer();const mediaHash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',media)),b=>b.toString(16).padStart(2,'0')).join('');
 if(mediaHash!==pack.media_sha256)throw Error('Replay media integrity mismatch');if(token!==generation)return;
 rig=new RigReplay(canvas,pack);window.activeRig=rig;rig.render(0);mediaURL=URL.createObjectURL(new Blob([media],{type:'video/mp4'}));source.src=mediaURL;
 const draw=(_,metadata)=>{if(token!==generation||!rig)return;try{rig.render(Math.round(metadata.mediaTime*rig.pack.fps));status.textContent=`Browser mesh frame ${rig.frame} · ${metadata.mediaTime.toFixed(3)}s · bundle/media hashes verified`;
 callback=source.requestVideoFrameCallback(draw);}catch(error){halt(error.message);}};callback=source.requestVideoFrameCallback(draw);await source.play();
 }catch(error){if(token===generation)halt(error.name==='AbortError'?'Stopped.':error.message);}
});
stop.addEventListener('click',()=>halt());document.addEventListener('visibilitychange',()=>{if(document.hidden)halt('Paused on hidden tab. Press Play to restart.');});
source.addEventListener('ended',()=>halt('Replay finished. Resources released.'));
canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();halt('WebGL context lost. Resources released; restart after restoration.');});
window.addEventListener('pagehide',()=>halt());
