package main

import (
	"bytes"
	"encoding/binary"
	"os"
	"syscall"
	"testing"
	"time"
)

func TestPacketClockRoundTrip(t *testing.T) {
	want := packet{1, 1796412371497, 1796412372855, 48000, 1, make([]byte, 960)}
	var buffer bytes.Buffer
	if e := writePacket(&buffer, want); e != nil {
		t.Fatal(e)
	}
	got, e := readPacket(&buffer)
	if e != nil {
		t.Fatal(e)
	}
	if got.capture != want.capture || got.present != want.present || !bytes.Equal(got.data, want.data) {
		t.Fatal("packet round-trip mismatch")
	}
}

func TestInheritedDescriptorCloseInterruptsBlockedRead(t *testing.T) {
	fds := []int{0, 0}
	if err := syscall.Pipe(fds); err != nil {
		t.Fatal(err)
	}
	defer syscall.Close(fds[1])
	media, err := openMedia(fds[0])
	if err != nil {
		t.Fatal(err)
	}
	defer media.Close()
	done := make(chan error, 1)
	go func() { _, err := readPacket(media); done <- err }()
	time.Sleep(20 * time.Millisecond)
	media.Close()
	select {
	case err := <-done:
		if !os.IsTimeout(err) && err == nil {
			t.Fatal("read unexpectedly succeeded")
		}
	case <-time.After(time.Second):
		t.Fatal("native deadline cannot interrupt media read")
	}
}
func TestRejectOversizedPacket(t *testing.T) {
	header := make([]byte, headerSize)
	copy(header, "LDM1")
	header[4] = 1
	binary.LittleEndian.PutUint16(header[6:8], headerSize)
	binary.LittleEndian.PutUint32(header[32:36], maxPayload+1)
	if _, e := readPacket(bytes.NewReader(header)); e == nil {
		t.Fatal("oversized packet accepted")
	}
}
func TestPlaneCopiesVisiblePixelsWithoutPadding(t *testing.T) {
	src := []byte{1, 2, 99, 99, 3, 4, 99, 99}
	dst := make([]byte, 4)
	if !plane(dst, src, 4, 2, 2) || !bytes.Equal(dst, []byte{1, 2, 3, 4}) {
		t.Fatal("stride handling incorrect")
	}
	if plane(dst, src[:4], 4, 2, 2) {
		t.Fatal("short plane accepted")
	}
}

func TestBoundedThreeMinuteTransportLifetime(t *testing.T) {
	c := config{Mode: "publish", MediaFD: 3, Seconds: 180, UID: "1002", RemoteUID: "0", Width: 640, Height: 360, FPS: 30}
	if err := validateConfig(c); err != nil {
		t.Fatal(err)
	}
	for _, seconds := range []int{0, 181} {
		c.Seconds = seconds
		if validateConfig(c) == nil {
			t.Fatalf("unsafe lifetime accepted: %d", seconds)
		}
	}
	c.Seconds = 120
	if err := validateConfig(c); err != nil {
		t.Fatal("existing lab lifetime refused", err)
	}
}
