package main

import (
	"sync"
	"time"
)

// A two-frame token bucket tolerates decode/callback bursts without thinning a
// genuine 30-fps stream. Prefer the SDK render clock to callback arrival times.
type frameLimiter struct {
	mu          sync.Mutex
	initialized bool
	last        int64
	credit      float64
}

func (l *frameLimiter) allow(renderMS, wallNS int64, fps int) bool {
	stamp := wallNS
	if renderMS > 0 {
		stamp = renderMS * int64(time.Millisecond)
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	if !l.initialized || stamp < l.last {
		l.initialized = true
		l.last = stamp
		l.credit = 2
	}
	l.credit += float64(stamp-l.last) / float64(time.Second) * float64(fps)
	if l.credit > 2 {
		l.credit = 2
	}
	l.last = stamp
	// Millisecond timestamps alternate 33/34ms at 30fps; allow rounding slack.
	if l.credit < .97 {
		return false
	}
	l.credit -= 1
	return true
}
