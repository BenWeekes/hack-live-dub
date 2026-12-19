package main

/*
#cgo pkg-config: libswscale libavutil
#include <libswscale/swscale.h>
#include <libavutil/pixfmt.h>
#include <libavutil/imgutils.h>
#include <libavutil/mem.h>
#include <stdlib.h>
#include <string.h>

static void rotate_plane(const uint8_t *src, int w, int h, int src_stride, uint8_t *dst, int stride, int rotation) {
    int dw = (rotation == 90 || rotation == 270) ? h : w;
    int dh = (rotation == 90 || rotation == 270) ? w : h;
    for(int y=0;y<dh;y++) for(int x=0;x<dw;x++) {
        int sx=x,sy=y;
        if(rotation==90){sx=y;sy=h-1-x;}
        else if(rotation==180){sx=w-1-x;sy=h-1-y;}
        else if(rotation==270){sx=w-1-y;sy=x;}
        dst[y*stride+x]=src[sy*src_stride+sx];
    }
}
static int normalize(const uint8_t *y,const uint8_t *u,const uint8_t *v,int ys,int us,int vs,
 int sw,int sh,int rotation,uint8_t *out,int dw,int dh,int fw,int fh) {
    int rw=(rotation==90||rotation==270)?fh:fw;
    int rh=(rotation==90||rotation==270)?fw:fh;
    uint8_t *target[4]={NULL};int ts[4]={0};
    if(av_image_alloc(target,ts,rw,rh,AV_PIX_FMT_YUV420P,32)<0)return -1;
    const uint8_t *input[4]={y,u,v,NULL};int strides[4]={ys,us,vs,0};
    struct SwsContext *ctx=sws_getContext(sw,sh,AV_PIX_FMT_YUV420P,rw,rh,AV_PIX_FMT_YUV420P,SWS_BILINEAR,NULL,NULL,NULL);
    if(!ctx){av_freep(&target[0]);return -1;}
    int n=sws_scale(ctx,input,strides,0,sh,target,ts);sws_freeContext(ctx);
    if(n!=rh){av_freep(&target[0]);return -1;}
    memset(out,16,dw*dh);memset(out+dw*dh,128,dw*dh/2);
    int x=((dw-fw)/2)&~1,top=((dh-fh)/2)&~1;
    rotate_plane(target[0],rw,rh,ts[0],out+top*dw+x,dw,rotation);
    rotate_plane(target[1],rw/2,rh/2,ts[1],out+dw*dh+(top/2)*(dw/2)+x/2,dw/2,rotation);
    rotate_plane(target[2],rw/2,rh/2,ts[2],out+dw*dh*5/4+(top/2)*(dw/2)+x/2,dw/2,rotation);
    av_freep(&target[0]);return 0;
}
*/
import "C"
import (
	"errors"
	"math"
	"unsafe"
)

func validPlane(data []byte, stride, w, h int) bool {
	return w >= 1 && h >= 1 && stride >= w && stride <= 16384 && len(data) >= (h-1)*stride+w
}
func normalizeFrame(y, u, v []byte, ys, us, vs, w, h, rotation, dw, dh int) ([]byte, error) {
	if w < 2 || h < 2 || w > 4096 || h > 4096 || w%2 != 0 || h%2 != 0 || dw < 2 || dh < 2 || dw > 1280 || dh > 720 || dw%2 != 0 || dh%2 != 0 ||
		(rotation != 0 && rotation != 90 && rotation != 180 && rotation != 270) ||
		!validPlane(y, ys, w, h) || !validPlane(u, us, w/2, h/2) || !validPlane(v, vs, w/2, h/2) {
		return nil, errors.New("invalid input I420 geometry")
	}
	if rotation == 0 && w == dw && h == dh {
		data := make([]byte, dw*dh*3/2)
		n := dw * dh
		plane(data[:n], y, ys, w, h)
		plane(data[n:n+n/4], u, us, w/2, h/2)
		plane(data[n+n/4:], v, vs, w/2, h/2)
		return data, nil
	}
	ow, oh := w, h
	if rotation == 90 || rotation == 270 {
		ow, oh = h, w
	}
	scale := math.Min(float64(dw)/float64(ow), float64(dh)/float64(oh))
	fw, fh := int(float64(ow)*scale)&^1, int(float64(oh)*scale)&^1
	if fw < 2 || fh < 2 {
		return nil, errors.New("unsupported video aspect ratio")
	}
	data := make([]byte, dw*dh*3/2)
	ret := C.normalize((*C.uint8_t)(unsafe.Pointer(&y[0])), (*C.uint8_t)(unsafe.Pointer(&u[0])), (*C.uint8_t)(unsafe.Pointer(&v[0])), C.int(ys), C.int(us), C.int(vs), C.int(w), C.int(h), C.int(rotation), (*C.uint8_t)(unsafe.Pointer(&data[0])), C.int(dw), C.int(dh), C.int(fw), C.int(fh))
	if ret != 0 {
		return nil, errors.New("video normalization failed")
	}
	return data, nil
}
