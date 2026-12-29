// One transferred image in flight; this worker owns and closes every received bitmap.
let landmarker;
let trackingCanvas,trackingContext;
self.onmessage = async ({data}) => {
  if (data.type === 'init') {
    try {
      const {FaceLandmarker, FilesetResolver} = await import('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/vision_bundle.mjs');
      const files = await FilesetResolver.forVisionTasks('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm');
      landmarker = await FaceLandmarker.createFromOptions(files, {
        baseOptions:{modelAssetPath:data.model, delegate:data.delegate},
        canvas:new OffscreenCanvas(1,1), runningMode:'VIDEO', numFaces:2,
        outputFaceBlendshapes:false, outputFacialTransformationMatrixes:false
      });
      self.postMessage({type:'ready',delegate:data.delegate});
    } catch (error) {self.postMessage({type:'init-error',error:String(error.message).slice(0,300)});}
    return;
  }
  if (data.type === 'frame') {
    const start=performance.now();
    try {
      let input=data.trackingImage??data.image;
      if(!data.trackingImage&&data.image.width>640){
        const height=Math.round(data.image.height*640/data.image.width);
        if(!trackingCanvas||trackingCanvas.height!==height){trackingCanvas=new OffscreenCanvas(640,height);trackingContext=trackingCanvas.getContext('2d');}
        trackingContext.drawImage(data.image,0,0,640,height);input=trackingCanvas;
      }
      const result=landmarker.detectForVideo(input,data.timestamp);
      self.postMessage({type:'result',sceneEpoch:data.sceneEpoch,sourceTime:data.sourceTime,observationTime:data.observationTime,loopId:data.loopId,ms:performance.now()-start,
        count:result.faceLandmarks.length, points:result.faceLandmarks.length===1 ? result.faceLandmarks[0] : null,
        image:data.image},[data.image]);
    } catch (error) {self.postMessage({type:'frame-error',error:String(error.message).slice(0,200)});}
    finally {data.image.close();data.trackingImage?.close();}
  }
};
