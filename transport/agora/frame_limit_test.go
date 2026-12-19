package main

import "testing"

func TestThirtyFPSPreservedDespiteArrivalBursts(t *testing.T) {
	var limiter frameLimiter
	for i := 0; i < 300; i++ {
		source := int64(1000 + i*1000/30)
		arrival := int64(i/2) * 66666667
		if !limiter.allow(source, arrival, 30) {
			t.Fatalf("30fps source frame %d dropped", i)
		}
	}
}
func TestHighFPSBoundedAndClockResetRecovers(t *testing.T) {
	var limiter frameLimiter
	accepted := 0
	for i := 0; i < 600; i++ {
		if limiter.allow(int64(1000+i*1000/60), int64(i)*16666667, 30) {
			accepted++
		}
	}
	if accepted < 299 || accepted > 302 {
		t.Fatalf("60fps input should cap near30, got%d in10s", accepted)
	}
	if !limiter.allow(100, 1, 30) {
		t.Fatal("new publisher clock did not reset limiter")
	}
}
func TestMissingSDKClockAllowsTwoFrameArrivalBursts(t *testing.T) {
	var limiter frameLimiter
	accepted := 0
	for i := 0; i < 300; i++ {
		if limiter.allow(0, int64(i/2)*66666667, 30) {
			accepted++
		}
	}
	if accepted != 300 {
		t.Fatalf("burst callback fallback thinned30fps input: %d", accepted)
	}
}
