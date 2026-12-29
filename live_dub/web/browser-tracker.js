// One transferred image in flight; this worker owns and closes every received bitmap.
let landmarker,refiner,mode='full-640';
let trackingCanvas,trackingContext,cropCanvas,cropContext;
self.onmessage = async ({data}) => {
  if (data.type === 'init') {
    try {
      const {FaceLandmarker, FilesetResolver} = await import('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/vision_bundle.mjs');
      const files = await FilesetResolver.forVisionTasks('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm');
      mode=data.mode??'full-640';
      const options={
        baseOptions:{modelAssetPath:data.model, delegate:data.delegate},
        runningMode:'VIDEO', numFaces:2,
        outputFaceBlendshapes:false, outputFacialTransformationMatrixes:false
      };
      landmarker = await FaceLandmarker.createFromOptions(files, {...options,canvas:new OffscreenCanvas(1,1)});
      if(mode==='face-640')refiner=await FaceLandmarker.createFromOptions(files,{...options,runningMode:'IMAGE',canvas:new OffscreenCanvas(1,1)});
      self.postMessage({type:'ready',delegate:data.delegate,mode});
    } catch (error) {self.postMessage({type:'init-error',error:String(error.message).slice(0,300)});}
    return;
  }
  if (data.type === 'frame') {
    const start=performance.now();
    try {
      let input=data.trackingImage??data.image;
      const target=Math.min(data.image.width,Number(mode.split('-')[1])||640);
      if(!data.trackingImage&&data.image.width>target){
        const height=Math.round(data.image.height*target/data.image.width);
        if(!trackingCanvas||trackingCanvas.width!==target||trackingCanvas.height!==height){trackingCanvas=new OffscreenCanvas(target,height);trackingContext=trackingCanvas.getContext('2d');}
        trackingContext.drawImage(data.image,0,0,target,height);input=trackingCanvas;
      }
      const result=landmarker.detectForVideo(input,data.timestamp);
      let points=result.faceLandmarks.length===1?result.faceLandmarks[0]:null;
      const tracking={mode,input:[input.width,input.height],refined:false,coarse_ms:performance.now()-start};
      if(refiner&&points){
        const refineStart=performance.now();
        const w=data.image.width,h=data.image.height,xs=points.map(p=>p.x*w),ys=points.map(p=>p.y*h);
        const left=Math.min(...xs),right=Math.max(...xs),top=Math.min(...ys),bottom=Math.max(...ys);
        const size=Math.min(w,h,Math.max(right-left,bottom-top)*1.6),x=Math.max(0,Math.min(w-size,(left+right-size)/2)),y=Math.max(0,Math.min(h-size,(top+bottom-size)/2));
        cropCanvas??=new OffscreenCanvas(640,640);cropContext??=cropCanvas.getContext('2d');
        cropContext.drawImage(data.image,x,y,size,size,0,0,640,640);
        const fine=refiner.detect(cropCanvas);
        if(fine.faceLandmarks.length===1){
          const candidate=fine.faceLandmarks[0].map(p=>({...p,x:(x+p.x*size)/w,y:(y+p.y*size)/h,z:p.z*size/w}));
          const shift=Math.hypot((candidate[1].x-points[1].x)*w,(candidate[1].y-points[1].y)*h);
          if(shift<Math.max(right-left,bottom-top)*.2){points=candidate;tracking.refined=true;}
          else tracking.refusal='Refined face disagrees with full-frame face';
        }else tracking.refusal='Refinement requires one face';
        tracking.cropSourceSize=size;tracking.cropInput=[640,640];
        tracking.refinement_ms=performance.now()-refineStart;
      }
      if(points)tracking.nativeMouthWidth=Math.hypot((points[61].x-points[291].x)*data.image.width,(points[61].y-points[291].y)*data.image.height);
      self.postMessage({type:'result',sceneEpoch:data.sceneEpoch,sourceTime:data.sourceTime,observationTime:data.observationTime,loopId:data.loopId,ms:performance.now()-start,
        count:result.faceLandmarks.length,points,tracking,
        image:data.image},[data.image]);
    } catch (error) {self.postMessage({type:'frame-error',error:String(error.message).slice(0,200)});}
    finally {data.image.close();data.trackingImage?.close();}
  }
};
