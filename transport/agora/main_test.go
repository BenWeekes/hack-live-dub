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

func TestAnnexBFrameClassification(t *testing.T) {
	for _, data := range [][]byte{{0, 0, 1, 0x65}, {0, 0, 0, 1, 9, 0x10, 0, 0, 1, 0x65, 0x88}} {
		if !h264KeyFrame(data) {
			t.Fatal("IDR access unit not classified as keyframe")
		}
	}
	if h264KeyFrame([]byte{0, 0, 1, 0x41, 0x88}) {
		t.Fatal("P frame classified as keyframe")
	}
	c := config{Mode: "subscribe", EncodedVideo: true, MediaFD: 3, Seconds: 120, UID: "1", RemoteUID: "2", Width: 640, Height: 360, FPS: 30}
	if validateConfig(c) == nil {
		t.Fatal("encoded fixture accepted for subscription")
	}
}

func TestPreservedPresentationClockForBurstAdmission(t *testing.T) {
	metadata := make([]byte, 20)
	copy(metadata, "LDT1")
	binary.LittleEndian.PutUint64(metadata[4:12], 1800000000033)
	binary.LittleEndian.PutUint64(metadata[12:20], 1800000000033)
	if preservedPTS(metadata) != 1800000000033 {
		t.Fatal("original presentation clock lost")
	}
	if preservedPTS([]byte("untrusted")) != -1 {
		t.Fatal("unknown metadata accepted")
	}
	binary.LittleEndian.PutUint64(metadata[12:20], ^uint64(0))
	if preservedPTS(metadata) != -1 {
		t.Fatal("negative original clock accepted")
	}
	for _, stamp := range []uint64{0, 5927150541552723000, 4102444800000} {
		binary.LittleEndian.PutUint64(metadata[4:12], stamp)
		binary.LittleEndian.PutUint64(metadata[12:20], stamp)
		if preservedPTS(metadata) != -1 {
			t.Fatal("implausible clock accepted")
		}
	}
	binary.LittleEndian.PutUint64(metadata[4:12], 1800000000033)
	binary.LittleEndian.PutUint64(metadata[12:20], 1800000000066)
	if preservedPTS(metadata) != -1 {
		t.Fatal("damaged duplicated clock accepted")
	}
}
