'use strict';
// Review clips are passive on load; starting one pauses any other review playback.
document.addEventListener('play',event=>{
 if(!(event.target instanceof HTMLMediaElement))return;
 for(const media of document.querySelectorAll('video,audio'))if(media!==event.target)media.pause();
},true);
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-seek]');if(!button)return;
 const video=button.closest('article')?.querySelector('video');if(!video)return;
 if(video.readyState===0){
  const ready=new Promise(resolve=>video.addEventListener('loadedmetadata',resolve,{once:true}));
  video.load();await ready;
 }
 video.currentTime=Number(button.dataset.seek);
 try{await video.play()}catch{}
});
