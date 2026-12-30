"""Validated, bounded controls for the explicit server appearance experiments."""
from dataclasses import asdict,dataclass,replace
import math

MODES=('baseline','progressive_skin','colour','nearest','blend','personal','auto')
PHOTO_MODES=('mesh','nearest','blend','personal','auto')

@dataclass(frozen=True)
class AppearanceOptions:
    mode: str='mesh'
    collect: bool=False
    colour: bool=False
    skin: bool=False
    lighting: bool=False
    opening_fit: bool=False
    opening_gain: float=1.
    palette: str='best'
    contrast: float=1.
    frozen: bool=False
    def report(self):return asdict(self)
    @property
    def enabled(self):return self.collect or self.colour or self.skin or self.lighting or self.mode!='mesh' or self.opening_fit or self.opening_gain!=1


def options_for(mode):
    if not isinstance(mode,str) or mode not in MODES:raise ValueError('Unsupported appearance technique')
    if mode=='baseline':return AppearanceOptions()
    if mode=='progressive_skin':return AppearanceOptions(collect=True,skin=True)
    if mode=='colour':return AppearanceOptions(collect=True,colour=True)
    return AppearanceOptions(mode=mode,collect=True,colour=True,lighting=mode in ('personal','auto'))


def parse_options(data,current=None):
    if not isinstance(data,dict):raise ValueError('Appearance settings must be an object')
    base=current or AppearanceOptions()
    if set(data)-set(base.report()):raise ValueError('Unknown appearance setting')
    for key,value in data.items():
        if key=='mode':
            if not isinstance(value,str) or value not in PHOTO_MODES:raise ValueError('Unsupported photo mode')
        elif key=='palette':
            if not isinstance(value,str) or value not in ('best','average'):raise ValueError('Unsupported colour estimate')
        elif key in ('opening_gain','contrast'):
            if type(value) not in (int,float) or not math.isfinite(value) or not .5<=value<=1.5:raise ValueError('Appearance gain must be between 0.5 and 1.5')
        elif type(value) is not bool:raise ValueError('Appearance toggles must be boolean')
    result=replace(base,**data)
    return result
