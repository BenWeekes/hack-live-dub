// A single clock and soundtrack for the experimental four-way comparison.
const videos=[...document.querySelectorAll('video')],master=videos[0],play=document.querySelector('#play'),seek=document.querySelector('#seek'),audio=document.querySelector('#audio'),clock=document.querySelector('#clock');
let playing=false,busy=false;
function sync(force=false){for(const v of videos.slice(1))if(force||Math.abs(v.currentTime-master.currentTime)>.045)v.currentTime=master.currentTime;seek.value=master.currentTime;clock.textContent=master.currentTime.toFixed(2)+' / 4.00 s';}
function pause(){playing=false;videos.forEach(v=>v.pause());play.textContent='Play comparison';}
play.addEventListener('click',async()=>{if(playing){pause();return;}if(master.currentTime>=3.95){videos.forEach(v=>v.currentTime=0);}sync(true);try{await Promise.all(videos.map(v=>v.play()));playing=true;play.textContent='Pause';}catch{pause();}});
seek.addEventListener('input',()=>{pause();videos.forEach(v=>v.currentTime=Number(seek.value));clock.textContent=Number(seek.value).toFixed(2)+' / 4.00 s';});
audio.addEventListener('change',()=>{master.muted=!audio.checked;});
master.addEventListener('timeupdate',()=>{if(!busy){busy=true;sync();busy=false;}});master.addEventListener('ended',pause);
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});window.addEventListener('pagehide',pause);
document.querySelector('#step').addEventListener('click',()=>{pause();const next=Math.min(3.966667,master.currentTime+1/30);videos.forEach(v=>v.currentTime=next);sync(true);});
for(const b of document.querySelectorAll('[data-fullscreen]'))b.addEventListener('click',()=>document.getElementById(b.dataset.fullscreen).requestFullscreen?.());

document.querySelector('#detailFrame')?.addEventListener('click',event=>{pause();const time=Number(event.currentTarget.dataset.time);videos.forEach(v=>v.currentTime=time);sync(true);});
