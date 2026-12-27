"""Check browser mel arithmetic against the native frontend, without neural weights."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import numpy as np
from live_dub.a2c52 import MelStream


@unittest.skipUnless(shutil.which('node'), 'Node is required for JavaScript mel parity')
class BrowserMelChecks(unittest.TestCase):
    def test_real_audio_windows_match_native_padding_fft_and_mel(self):
        t=np.arange(16000,dtype=np.float64)/16000
        samples=(.2*np.sin(2*np.pi*220*t)+.03*np.cos(2*np.pi*701*t)).astype(np.float32)
        native=MelStream().push(samples)
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-audio.js'
        script="""
import fs from 'node:fs';
const source=fs.readFileSync(process.argv[1],'utf8');
const {audioMelColumns,melWindow}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const samples=Float32Array.from(JSON.parse(fs.readFileSync(0,'utf8'))),cols=audioMelColumns(samples),out=[];
for(let i=0;;i++){const window=melWindow(cols,i);if(!window)break;out.push(Array.from(window));}
process.stdout.write(JSON.stringify(out));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],
                              input=json.dumps(samples.tolist()),capture_output=True,text=True,
                              check=True,timeout=15)
        actual=np.asarray(json.loads(result.stdout))
        expected=np.asarray(native).reshape(len(native),-1)
        self.assertEqual(actual.shape,expected.shape)
        np.testing.assert_allclose(actual,expected,atol=2e-5,rtol=0)
