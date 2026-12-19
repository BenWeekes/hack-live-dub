"""Opt-in GL BT.709 limited-range I420 conversions on the render owner's context.

Keep the established plane order, edge-clamped linear chroma upsampling and 2x2
box chroma downsampling. Readback remains necessary for CPU landmark/RTC inputs.
"""
import moderngl
import numpy as np

VERTEX='''#version 330
out vec2 uv;
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}
'''
DECODE='''#version 330
uniform sampler2D yplane,uplane,vplane;
in vec2 uv;out vec4 colour;
void main(){float y=(texture(yplane,uv).r*255.-16.)/219.;
float u=(texture(uplane,uv).r*255.-128.)/224.;
float v=(texture(vplane,uv).r*255.-128.)/224.;
colour=vec4(y+1.8556*u,y-.187324*u-.468124*v,y+1.5748*v,1.);}
'''
ENCODE_Y='''#version 330
uniform sampler2D bgr;in vec2 uv;out vec4 colour;
void main(){vec3 p=texture(bgr,uv).rgb;float y=dot(p,vec3(.0722,.7152,.2126));colour=vec4((16.+219.*y)/255.,0.,0.,1.);}
'''
ENCODE_UV='''#version 330
uniform sampler2D bgr;in vec2 uv;out vec4 colour;
void main(){ivec2 q=ivec2(gl_FragCoord.xy)*2;
vec3 p=(texelFetch(bgr,q,0).rgb+texelFetch(bgr,q+ivec2(1,0),0).rgb+
texelFetch(bgr,q+ivec2(0,1),0).rgb+texelFetch(bgr,q+ivec2(1,1),0).rgb)*.25;
float y=dot(p,vec3(.0722,.7152,.2126));
colour=vec4((128.+224.*(p.r-y)/1.8556)/255.,(128.+224.*(p.b-y)/1.5748)/255.,0.,1.);}
'''


class GpuColour:
    def __init__(self,ctx,width,height):
        if width%2 or height%2 or not 2<=width<=1280 or not 2<=height<=720:
            raise ValueError('Invalid bounded conversion dimensions')
        if ctx.info.get('GL_MAX_TEXTURE_IMAGE_UNITS',0)<24:
            raise ValueError('GPU colour requires 24 fragment texture units')
        self.ctx,self.width,self.height=ctx,width,height;self.resources=[]
        try:
            def own(resource):
                self.resources.append(resource);return resource
            def texture(size,components):
                t=ctx.texture(size,components,dtype='f1');t.repeat_x=t.repeat_y=False
                t.filter=(moderngl.NEAREST,moderngl.NEAREST);self.resources.append(t);return t
            self.y=texture((width,height),1);self.u=texture((width//2,height//2),1);self.v=texture((width//2,height//2),1)
            self.u.filter=self.v.filter=(moderngl.LINEAR,moderngl.LINEAR)
            self.bgr=texture((width,height),3);self.encoded_y=texture((width,height),1);self.encoded_uv=texture((width//2,height//2),2)
            def pass_(fragment,texture):
                p=own(ctx.program(vertex_shader=VERTEX,fragment_shader=fragment));v=own(ctx.vertex_array(p,[]));f=own(ctx.framebuffer([texture]));return p,v,f
            self.decoder=pass_(DECODE,self.bgr);self.encoder_y=pass_(ENCODE_Y,self.encoded_y);self.encoder_uv=pass_(ENCODE_UV,self.encoded_uv)
            # 20–23 are outside the renderer's material/adaptation bindings.
            for unit,name in enumerate(('yplane','uplane','vplane'),20):self.decoder[0][name].value=unit
            self.encoder_y[0]['bgr'].value=self.encoder_uv[0]['bgr'].value=23
        except BaseException:
            self.close();raise

    def draw(self,stage):
        _,vao,fbo=stage
        # A scope captures its restore state at creation. Build it at this call,
        # after the renderer has selected its current framebuffer/enables.
        scope=self.ctx.scope(framebuffer=fbo,enable_only=moderngl.NOTHING)
        try:
            with scope:vao.render(moderngl.TRIANGLES,vertices=3)
        finally:scope.release()

    def decode(self,data,width=None,height=None):
        if (width is not None and width!=self.width) or (height is not None and height!=self.height) or len(data)!=self.width*self.height*3//2:
            raise ValueError('Unexpected I420 input')
        size=self.width*self.height
        self.y.write(data[:size]);self.u.write(data[size:size+size//4]);self.v.write(data[size+size//4:])
        for unit,t in enumerate((self.y,self.u,self.v),20):t.use(unit)
        self.draw(self.decoder)
        return np.frombuffer(self.bgr.read(alignment=1),np.uint8).reshape(self.height,self.width,3).copy()

    def encode(self,bgr):
        if bgr.dtype!=np.uint8 or bgr.shape!=(self.height,self.width,3):raise ValueError('Unexpected BGR input')
        self.bgr.write(np.ascontiguousarray(bgr).tobytes(),alignment=1);self.bgr.use(23)
        self.draw(self.encoder_y);self.draw(self.encoder_uv)
        y=self.encoded_y.read(alignment=1)
        uv=np.frombuffer(self.encoded_uv.read(alignment=1),np.uint8).reshape(-1,2)
        return y+uv[:,0].tobytes()+uv[:,1].tobytes()

    def close(self):
        for resource in reversed(self.resources):resource.release()
        self.resources=[]
