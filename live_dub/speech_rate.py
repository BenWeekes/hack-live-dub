"""Bounded single-channel, pitch-preserving streaming speech rate conversion.

Uses the operator's installed Rubber Band library, never a resampling-rate trick.
Each instance belongs to one source utterance and stays on its event-loop owner.
"""
import ctypes as C
import ctypes.util
import numpy as np

_library=None


def library():
    global _library
    if _library is not None:return _library
    name=C.util.find_library('rubberband')
    if not name:raise RuntimeError('Speech fitting requires the external Rubber Band library')
    lib=C.CDLL(name)
    pointer=C.POINTER(C.c_float);channels=C.POINTER(pointer)
    signatures={
        'new':([C.c_uint,C.c_uint,C.c_int,C.c_double,C.c_double],C.c_void_p),
        'delete':([C.c_void_p],None),
        'set_time_ratio':([C.c_void_p,C.c_double],None),
        'get_preferred_start_pad':([C.c_void_p],C.c_uint),
        'get_start_delay':([C.c_void_p],C.c_uint),
        'process':([C.c_void_p,channels,C.c_uint,C.c_int],None),
        'available':([C.c_void_p],C.c_int),
        'retrieve':([C.c_void_p,channels,C.c_uint],C.c_uint),
    }
    for name,(args,result) in signatures.items():
        try:fn=getattr(lib,'rubberband_'+name)
        except AttributeError:raise RuntimeError('Speech fitting requires Rubber Band 3 or later') from None
        fn.argtypes=args;fn.restype=result
    _library=lib
    return lib


class SpeechRate:
    def __init__(self,speed=1.0):
        self.lib=library();self.state=None;self.finished=False;self.pending=bytearray()
        if not 1<=speed<=2.5:raise ValueError('Speech speed must be between 1 and 2.5')
        # RealTime | ThreadingNever | WindowShort; fast R2 engine, pitch ratio 1.
        self.state=self.lib.rubberband_new(48000,1,0x00110001,1/speed,1.0)
        if not self.state:raise RuntimeError('Could not initialize speech fitting')
        self.discard=int(self.lib.rubberband_get_start_delay(self.state))
        pad=int(self.lib.rubberband_get_preferred_start_pad(self.state))
        try:self.process(np.zeros(pad,'f4'))
        except BaseException:
            self.close();raise

    def set_speed(self,speed):
        if not 1<=speed<=2.5:raise ValueError('Speech speed must be between 1 and 2.5')
        if self.state and not self.finished:self.lib.rubberband_set_time_ratio(self.state,1/speed)

    def process(self,samples,final=False):
        if not self.state or self.finished:raise RuntimeError('Speech fitter is closed')
        samples=np.ascontiguousarray(samples,dtype='f4')
        pointers=(C.POINTER(C.c_float)*1)(samples.ctypes.data_as(C.POINTER(C.c_float)))
        self.lib.rubberband_process(self.state,pointers,len(samples),int(final))
        self.finished=bool(final)
        available=self.lib.rubberband_available(self.state)
        if available>0:
            if available>48000*10:raise RuntimeError('Speech fitting output exceeded bound')
            output=np.empty(available,'f4')
            pointers=(C.POINTER(C.c_float)*1)(output.ctypes.data_as(C.POINTER(C.c_float)))
            count=self.lib.rubberband_retrieve(self.state,pointers,available)
            output=output[:count]
            skip=min(self.discard,len(output));self.discard-=skip;output=output[skip:]
            self.pending.extend(np.rint(np.clip(output,-1,1)*32767).astype('<i2').tobytes())

    def read(self,count):
        result=bytes(self.pending[:count*2]);del self.pending[:len(result)]
        return result

    def close(self):
        if self.state:self.lib.rubberband_delete(self.state);self.state=None
        self.pending.clear()
