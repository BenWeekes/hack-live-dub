"""Limited-range BT.709 I420 boundary; never use OpenCV's BT.601 default."""
import cv2
import numpy as np


def decode_i420(data, width, height):
    if width%2 or height%2 or len(data)!=width*height*3//2:
        raise ValueError('Invalid I420 format')
    x=np.frombuffer(data,np.uint8)
    size=width*height
    y=(x[:size].reshape(height,width).astype(np.float32)-16)/219
    u=(x[size:size+size//4].reshape(height//2,width//2).astype(np.float32)-128)/224
    v=(x[size+size//4:].reshape(height//2,width//2).astype(np.float32)-128)/224
    u=cv2.resize(u,(width,height),interpolation=cv2.INTER_LINEAR)
    v=cv2.resize(v,(width,height),interpolation=cv2.INTER_LINEAR)
    b=y+1.8556*u
    r=y+1.5748*v
    g=y-.187324*u-.468124*v
    return np.rint(np.clip(np.stack([b,g,r],axis=-1),0,1)*255).astype(np.uint8)


def encode_i420(bgr):
    height,width,channels=bgr.shape
    if width%2 or height%2 or channels!=3:
        raise ValueError('Invalid BGR format')
    b,g,r=(bgr.astype(np.float32)/255).transpose(2,0,1)
    y=.2126*r+.7152*g+.0722*b
    u=(b-y)/1.8556
    v=(r-y)/1.5748
    down=lambda plane:plane.reshape(height//2,2,width//2,2).mean((1,3))
    byte=lambda plane:np.rint(np.clip(plane,0,255)).astype(np.uint8).tobytes()
    return byte(16+219*y)+byte(128+224*down(u))+byte(128+224*down(v))


# SIMD affine colour transforms retain BT.709 limited range. The default path
# remains unchanged; float arithmetic order can differ by one rounded code level.
_ENCODE = np.array([[219*.0722/255,219*.7152/255,219*.2126/255,16],
                    [224*(1-.0722)/1.8556/255,-224*.7152/1.8556/255,-224*.2126/1.8556/255,128],
                    [-224*.0722/1.5748/255,-224*.7152/1.5748/255,224*(1-.2126)/1.5748/255,128]],np.float32)
_DECODE = np.array([[255/219,255*1.8556/224,0,-255*(16/219+128*1.8556/224)],
                    [255/219,-255*.187324/224,-255*.468124/224,255*(-16/219+128*(.187324+.468124)/224)],
                    [255/219,0,255*1.5748/224,-255*(16/219+128*1.5748/224)]],np.float32)


def encode_i420_fast(bgr):
    height,width,channels=bgr.shape
    if width%2 or height%2 or channels!=3 or bgr.dtype!=np.uint8:
        raise ValueError('Invalid BGR format')
    yuv=cv2.transform(bgr.astype(np.float32),_ENCODE)
    byte=lambda x:np.rint(np.clip(x,0,255)).astype(np.uint8).tobytes()
    uv=cv2.resize(yuv[:,:,1:],(width//2,height//2),interpolation=cv2.INTER_AREA)
    return byte(yuv[:,:,0])+byte(uv[:,:,0])+byte(uv[:,:,1])


def decode_i420_fast(data,width,height):
    if width%2 or height%2 or len(data)!=width*height*3//2:
        raise ValueError('Invalid I420 format')
    x=np.frombuffer(data,np.uint8);size=width*height
    y=x[:size].reshape(height,width).astype(np.float32)
    u=x[size:size+size//4].reshape(height//2,width//2).astype(np.float32)
    v=x[size+size//4:].reshape(height//2,width//2).astype(np.float32)
    u=cv2.resize(u,(width,height),interpolation=cv2.INTER_LINEAR)
    v=cv2.resize(v,(width,height),interpolation=cv2.INTER_LINEAR)
    bgr=cv2.transform(cv2.merge([y,u,v]),_DECODE)
    return np.rint(np.clip(bgr,0,255)).astype(np.uint8)


def preserve_source_i420(source, encoded, alpha, width, height):
    """Retain original source code values outside current generated/jaw support.

    Chroma is shared by 2×2 pixels, so retain/replace each complete chroma cell.
    This prevents a full-frame RGB round trip from changing the original body.
    """
    size=width*height
    if len(source)!=size*3//2 or len(encoded)!=len(source) or alpha.shape!=(height,width):
        raise ValueError('Mismatched current-source composite')
    mask=alpha>0
    chroma=mask.reshape(height//2,2,width//2,2).any((1,3))
    original=np.frombuffer(source,'u1');result=np.frombuffer(encoded,'u1').copy()
    result[:size].reshape(height,width)[~mask]=original[:size].reshape(height,width)[~mask]
    for offset in (size,size*5//4):
        result[offset:offset+size//4].reshape(height//2,width//2)[~chroma]=original[offset:offset+size//4].reshape(height//2,width//2)[~chroma]
    return result.tobytes()


def encode_i420_composite(source,bgr,alpha):
    """Encode only the current face support, retaining all other source samples."""
    height,width=bgr.shape[:2];size=width*height
    if len(source)!=size*3//2 or alpha.shape!=(height,width):raise ValueError('Mismatched composite')
    mask=alpha>0
    x,y,w,h=cv2.boundingRect(mask.astype('u1'))
    if not w or not h:return bytes(source)
    right=min(width,(x+w+1)//2*2);bottom=min(height,(y+h+1)//2*2)
    x=x//2*2;y=y//2*2;w=right-x;h=bottom-y
    encoded=np.frombuffer(encode_i420_fast(bgr[y:bottom,x:right]),'u1')
    output=np.frombuffer(source,'u1').copy();local=mask[y:bottom,x:right]
    output[:size].reshape(height,width)[y:bottom,x:right][local]=encoded[:w*h].reshape(h,w)[local]
    chroma=local.reshape(h//2,2,w//2,2).any((1,3))
    for offset,local_offset in ((size,w*h),(size*5//4,w*h*5//4)):
        dest=output[offset:offset+size//4].reshape(height//2,width//2)[y//2:bottom//2,x//2:right//2]
        dest[chroma]=encoded[local_offset:local_offset+w*h//4].reshape(h//2,w//2)[chroma]
    return output.tobytes()
