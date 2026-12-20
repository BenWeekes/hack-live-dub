"""Pitch preservation, fixed deadlines and identical fitted PCM readers."""
import ctypes.util
import unittest
import numpy as np
from live_dub.speech_rate import SpeechRate
from live_dub.source_slots import SourceSlots,DELAY,RATE
from live_dub.pcm_ledger import PcmLedger


@unittest.skipUnless(ctypes.util.find_library('rubberband'),'External speech fitting library not installed')
class SpeechRateChecks(unittest.TestCase):
    def tone(self,count):
        return np.rint(np.sin(2*np.pi*440*np.arange(count)/RATE)*8000).astype('<i2')

    def test_faster_speech_shortens_duration_without_raising_pitch(self):
        for speed in (1.25,1.5,2.,2.5):
            converter=SpeechRate(speed)
            try:
                tone=self.tone(RATE).astype('f4')/32768
                for start in range(0,len(tone),1024):converter.process(tone[start:start+1024],final=start+1024>=len(tone))
                output=np.frombuffer(converter.read(2*RATE),'<i2').astype('f4')
                self.assertAlmostEqual(len(output)/RATE,1/speed,delta=.025)
                middle=output[len(output)//4:3*len(output)//4]
                frequency=np.argmax(abs(np.fft.rfft(middle)))*RATE/len(middle)
                self.assertAlmostEqual(frequency,440,delta=12)
            finally:converter.close();converter.close()

    def test_fit_preserves_deadlines_and_the_two_reader_pcm_contract(self):
        slots=SourceSlots(max_rate=1.6,base_rate=1.1)
        slots.open(1,0);slots.progress(1,RATE,True)
        slots.audio(1,self.tone(round(RATE*1.4)).tobytes(),last=True)
        slots.open(2,RATE);slots.progress(2,2*RATE,True)
        slots.audio(2,self.tone(RATE).tobytes(),last=True)
        ledger=PcmLedger();parts=[]
        try:
            end=DELAY+2*RATE
            for start in range(0,end,480):
                block=slots.commit(start,min(end,start+480));parts.append(block);ledger.append(block)
                ledger.read('publisher',len(block)//2)
                if ledger.readers['publisher'].sample%1920==0:ledger.read('model',1920)
            ledger.read('model',ledger.tail-ledger.readers['model'].sample)
            self.assertTrue(ledger.evidence()['identical_pcm'])
            output=np.frombuffer(b''.join(parts),'<i2')
            self.assertFalse(np.any(output[:DELAY]))
            self.assertGreater(np.sqrt(np.mean(output[DELAY+480:DELAY+RATE-480].astype('f4')**2)),3000)
            self.assertEqual(slots.events[1]['playout_start_ms'],(DELAY+RATE)*1000/RATE)
            self.assertGreater(slots.completed[1]['max_applied_rate'],1.3)
            self.assertLessEqual(slots.completed[1]['max_applied_rate'],1.6)
        finally:slots.close()

    def test_invalid_limits_are_rejected(self):
        for maximum,base in [(0,1),(3,1),(1,1.2),(float('nan'),1)]:
            with self.assertRaises(ValueError):SourceSlots(maximum,base)

    def test_provider_delay_changes_both_slot_start_and_finite_end(self):
        slots=SourceSlots(delay_ms=5500)
        slots.limit_source(RATE);slots.open(1,0);slots.progress(1,RATE,True)
        slots.audio(1,self.tone(2*RATE).tobytes(),last=True)
        delay=round(RATE*5.5)
        output=np.frombuffer(slots.commit(0,delay+2*RATE),'<i2')
        self.assertFalse(np.any(output[:delay]));self.assertTrue(np.any(output[delay:delay+RATE]))
        self.assertFalse(np.any(output[delay+RATE:]));self.assertEqual(slots.evidence()['delay_ms'],5500)

    def test_shallow_first_chunk_is_not_delayed_by_stretcher_startup(self):
        slots=SourceSlots(max_rate=1.6,base_rate=1.1)
        try:
            slots.open(1,0);slots.progress(1,RATE,True)
            slots.audio(1,self.tone(960).tobytes())
            slots.commit(0,DELAY)
            output=slots.commit(DELAY,DELAY+480)
            self.assertTrue(any(output));self.assertEqual(slots.slots[1].cursor,480)
            self.assertEqual(slots.counts['in_slot_silence_samples'],0)
        finally:slots.close()

    def test_only_already_received_near_zero_quiet_runs_are_shortened(self):
        slots=SourceSlots(max_rate=1.6,base_rate=1.1)
        try:
            slots.open(1,0);slots.progress(1,3*RATE,True)
            voice=self.tone(RATE//2).tobytes()
            slots.audio(1,voice+bytes(RATE*2)+voice,last=True)
            self.assertEqual(slots.slots[1].quiet_removed,RATE*4//5)
            self.assertEqual(len(slots.slots[1].pcm),len(voice)*2+RATE//5*2)
            self.assertEqual(slots.slots[1].pcm[:len(voice)],voice)
            self.assertEqual(slots.slots[1].pcm[-len(voice):],voice)
        finally:slots.close()

    def test_late_empty_final_flushes_audio_held_by_the_stretcher(self):
        slots=SourceSlots(max_rate=1.6,base_rate=1.1)
        try:
            slots.open(1,0);slots.progress(1,RATE,True)
            slots.audio(1,self.tone(16000).tobytes())
            slots.commit(0,DELAY)
            position=DELAY
            while slots.slots[1].pcm:
                slots.commit(position,position+480);position+=480
            slots.audio(1,b'',last=True)
            before=slots.slots[1].cursor
            for _ in range(20):slots.commit(position,position+480);position+=480
            self.assertGreater(slots.slots[1].cursor,before)
            self.assertTrue(slots.slots[1].rate is None or slots.slots[1].rate.finished)
        finally:slots.close()

    def test_rolling_fence_is_not_reported_as_a_final_duration_requirement(self):
        slots=SourceSlots(max_rate=1.6,base_rate=1.1)
        try:
            slots.open(1,0);slots.progress(1,RATE)
            slots.audio(1,self.tone(3*RATE).tobytes())
            slots.commit(0,DELAY)
            slots.commit(DELAY,DELAY+480)
            self.assertEqual(slots.slots[1].max_required_rate,1)
            self.assertEqual(slots.slots[1].max_applied_rate,1.1)
        finally:slots.close()

if __name__=='__main__':unittest.main()
