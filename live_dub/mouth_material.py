"""Static reference-atlas statistics for opt-in interior colour uniforms."""
import numpy as np


def linear(colour):
    x=np.asarray(colour,np.float32)/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def display(colour):
    x=np.clip(colour,0,1)
    return np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055)*255


def material_reference(image,role):
    luminance=np.asarray(image,dtype='f4')@np.array([.0722,.7152,.2126],'f4')/255
    x=np.arange(image.shape[1])[None]/max(1,image.shape[1]-1)
    tooth=np.broadcast_to(x<.245,luminance.shape)
    if role=='bag':masks=[np.zeros_like(tooth),np.zeros_like(tooth),np.ones_like(tooth)]
    else:masks=[tooth,~tooth&(luminance>=.14),~tooth&(luminance<.14)]
    return tuple(float(np.median(luminance[m])) if m.any() else fallback for m,fallback in zip(masks,(.65,.35,.08)))
