"""Stalled publication must not let inference overflow the immutable PCM ledger."""
from collections import Counter
import unittest
from live_dub.live_session import LiveSession,MODEL_QUANTUM,RATE,model_horizon
from live_dub.pcm_ledger import PcmLedger


class ModelBackpressureChecks(unittest.TestCase):
    def make_session(self):
        s=object.__new__(LiveSession)
        s.headroom_ms=2000;s.ledger=PcmLedger();s.translator=None;s.counts=Counter()
        return s

    def test_observed_stalled_publisher_boundary_pauses_and_recovers(self):
        s=self.make_session();s.now_sample=lambda:760000
        s.ledger.silence_until(335040)
        s.ledger.read('publisher',335040);s.ledger.read('model',335040)
        s.ledger.silence_until(719020);s.ledger.read('model',718080-335040)
        original=s.ledger.tail
        until=s.model_read_until()
        self.assertLess(until,s.ledger.readers['model'].sample+MODEL_QUANTUM)
        self.assertEqual(s.ledger.tail,original,'Already committed PCM must not be overwritten')
        self.assertEqual(s.counts['model_backpressure_cycles'],1)
        s.ledger.read('publisher',4800)
        until=s.model_read_until()
        self.assertGreaterEqual(until,s.ledger.readers['model'].sample+MODEL_QUANTUM)
        s.ledger.read('model',MODEL_QUANTUM)
        self.assertLessEqual(s.ledger.tail-min(r.sample for r in s.ledger.readers.values()),s.ledger.limit)
        self.assertEqual(s.ledger.evidence()['verified_identical_through_sample'],339840)

    def test_normal_lookahead_and_retention_limit_are_unchanged(self):
        s=self.make_session();s.now_sample=lambda:RATE
        self.assertEqual(s.model_read_until(),model_horizon(RATE,2000))
        self.assertEqual(s.ledger.limit,8*RATE)
        self.assertEqual(s.counts['model_backpressure_cycles'],0)

    def test_inference_can_be_slowest_reader_after_a_startup_stall(self):
        s=self.make_session();s.now_sample=lambda:19*RATE
        s.ledger.silence_until(384000)
        s.ledger.read('publisher',384000);s.ledger.read('model',384000)
        s.ledger.silence_until(473760)
        s.ledger.read('publisher',473760-384000);s.ledger.read('model',468480-384000)
        until=s.model_read_until()
        self.assertLessEqual(until-468480,s.ledger.limit)
        self.assertLessEqual(s.ledger.tail-468480,s.ledger.limit)
        s.ledger.read('model',MODEL_QUANTUM)
        self.assertGreater(s.model_read_until(),until)
