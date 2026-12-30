"""Render-owner GPU placement of cropped photos; no source-frame GPU history."""
import cv2
import numpy as np
from .mouth_photo import ring_points,ring_triangles

VERT='''#version 330
uniform vec2 targetSize;
in vec2 xy; in vec2 uv; in float alpha;
out vec2 vUV; out float vAlpha;
void main(){gl_Position=vec4((xy.x+.5)/targetSize.x*2.-1.,1.-(xy.y+.5)/targetSize.y*2.,0.,1.);vUV=uv;vAlpha=alpha;}
'''
FRAG='''#version 330
uniform sampler2D source; uniform vec3 gain; uniform int interior;
in vec2 vUV; in float vAlpha;
layout(location=0) out vec4 lips;layout(location=1) out vec4 oral;
vec3 dec(vec3 c){return mix(c/12.92,pow((c+.055)/1.055,vec3(2.4)),step(vec3(.04045),c));}
vec3 enc(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(vec3(.0031308),c));}
void main(){float a=clamp(vAlpha,0.,1.);vec3 c=enc(dec(texture(source,vUV).rgb)*gain);lips=interior==0?vec4(c*a,a):vec4(0.);oral=interior==1?vec4(c*a,a):vec4(0.);}
'''


class PhotoGPU:
    def __init__(self,ctx):
        import moderngl
        self.ctx=ctx;self.gl=moderngl;self.cache={};self.resources=[]
        def own(resource):
            self.resources.append(resource);return resource
        try:
            self.program=own(ctx.program(vertex_shader=VERT,fragment_shader=FRAG))
            self.buffer=own(ctx.buffer(reserve=120*3*5*4))
            self.vao=own(ctx.vertex_array(self.program,[(self.buffer,'2f 2f 1f','xy','uv','alpha')]))
            self.layers=[own(ctx.texture((512,512),4)) for _ in range(2)]
            self.fbo=own(ctx.framebuffer(self.layers))
        except BaseException:
            self.close();raise
    def trim(self,ids):
        for key in list(self.cache):
            if key not in ids:self.cache.pop(key).release()
    def layer(self,entry,target,frame_shape,lighting):
        o=entry['observation'];source=ring_points(o.rings);dest=ring_points(target)
        low=np.maximum(np.floor(dest.min(0)).astype(int)-1,0)
        high=np.minimum(np.ceil(dest.max(0)).astype(int)+2,frame_shape[1::-1])
        if (high<=low).any() or (source<0).any() or (source>=o.image.shape[1::-1]).any():return None
        w,h=map(int,high-low)
        if w*h>256*256 or max(w,h)>512:return None
        local=dest-low;triangles=ring_triangles(source,local)
        if not triangles:return None
        image=o.image;sh,sw=image.shape[:2]
        texture=self.cache.get(entry['id'])
        if texture is None:
            texture=self.ctx.texture((sw,sh),3,np.ascontiguousarray(image).tobytes(),alignment=1)
            texture.filter=(self.gl.LINEAR,self.gl.LINEAR);texture.repeat_x=texture.repeat_y=False
            self.cache[entry['id']]=texture
        sa=o.rings[30]-o.rings[20];ta=target[30]-target[20];den=max(float(sa@sa),.01)
        a=float(sa@ta/den);b=float((sa[0]*ta[1]-sa[1]*ta[0])/den)
        rotation=np.array([[a,-b],[b,a]],'f4')
        cs=(o.rings[5]+o.rings[15])/2;ct=(target[5]+target[15])/2
        affine=np.column_stack((rotation,ct-rotation@cs)).astype('f4');inverse=cv2.invertAffineTransform(affine)
        native=cv2.transform(target[:20][None].astype('f4'),inverse)[0]
        if (native<0).any() or (native>=image.shape[1::-1]).any():return None
        ids=np.asarray(triangles,np.int32).ravel();alpha=np.r_[np.ones(60),np.zeros(20)]
        lip=np.column_stack((local[ids],(source[ids]+.5)/[sw,sh],alpha[ids])).astype('f4')
        center=(target[5]+target[15])/2
        fan=np.array([[20,i,(i+1)%20] for i in range(20)],np.int32).ravel()
        target_inner=np.vstack((target[:20],center));uv=cv2.transform(target_inner[None].astype('f4'),inverse)[0]
        oral=np.column_stack((target_inner[fan]-low,(uv[fan]+.5)/[sw,sh],np.ones(len(fan)))).astype('f4')
        previous_viewport=self.ctx.viewport
        scope=self.ctx.scope(framebuffer=self.fbo,enable_only=0)
        try:
            with scope:
                self.ctx.viewport=(0,0,w,h);self.fbo.clear(0,0,0,0)
                texture.use(0);self.program['source'].value=0;self.program['targetSize'].value=(w,h)
                self.program['gain'].value=tuple(np.clip(lighting,.85,1.15))
                self.program['interior'].value=0;self.buffer.write(lip.tobytes());self.vao.render(self.gl.TRIANGLES,vertices=len(lip))
                self.program['interior'].value=1;self.buffer.write(oral.tobytes());self.vao.render(self.gl.TRIANGLES,vertices=len(oral))
                pixels=[np.frombuffer(self.fbo.read(viewport=(0,0,w,h),components=4,attachment=i,alignment=1),np.uint8).reshape(h,w,4)[::-1].copy() for i in (0,1)]
        finally:
            self.ctx.viewport=previous_viewport;scope.release()
        def straight(p):return np.clip(p[:,:,:3].astype('f4')/np.maximum(p[:,:,3:]/255.,.001),0,255)
        return dict(low=low,high=high,lip=straight(pixels[0]),lip_alpha=pixels[0][:,:,3].astype('f4')/255,
                    interior=straight(pixels[1]),inner_alpha=pixels[1][:,:,3].astype('f4')/255)
    def close(self):
        for resource in self.cache.values():resource.release()
        self.cache.clear()
        for resource in reversed(self.resources):resource.release()
        self.resources.clear()
