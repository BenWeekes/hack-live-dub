package main

import "testing"

func TestNormalizeRotation(t *testing.T) {
	y := make([]byte, 32)
	for i := range y {
		y[i] = byte(i)
	}
	uv := []byte{128, 128, 128, 128, 128, 128, 128, 128}
	for _, c := range []struct {
		rotation, dw, dh int
		first            byte
	}{{0, 8, 4, 0}, {90, 4, 8, 24}, {180, 8, 4, 31}, {270, 4, 8, 7}} {
		out, err := normalizeFrame(y, uv, uv, 8, 4, 4, 8, 4, c.rotation, c.dw, c.dh)
		if err != nil || out[0] != c.first || len(out) != c.dw*c.dh*3/2 {
			t.Fatalf("rotation %d: %v %v", c.rotation, out, err)
		}
	}
}
func TestNormalizeLetterboxAndUnsupportedInput(t *testing.T) {
	y := make([]byte, 32)
	for i := range y {
		y[i] = 90
	}
	uv := make([]byte, 8)
	for i := range uv {
		uv[i] = 128
	}
	out, err := normalizeFrame(y, uv, uv, 8, 4, 4, 8, 4, 0, 8, 8)
	if err != nil {
		t.Fatal(err)
	}
	if out[0] != 16 || out[2*8] != 90 || out[7*8] != 16 {
		t.Fatal("aspect ratio or black border incorrect")
	}
	if _, err := normalizeFrame(y[:2], uv, uv, 8, 4, 4, 8, 4, 0, 8, 8); err == nil {
		t.Fatal("short source plane accepted")
	}
	if _, err := normalizeFrame(y, uv, uv, 8, 4, 4, 8, 4, 45, 8, 8); err == nil {
		t.Fatal("invalid rotation accepted")
	}
}
func TestNormalizeFullHD(t *testing.T) {
	y := make([]byte, 1920*1080)
	for i := range y {
		y[i] = 100
	}
	uv := make([]byte, len(y)/4)
	for i := range uv {
		uv[i] = 128
	}
	out, err := normalizeFrame(y, uv, uv, 1920, 960, 960, 1920, 1080, 0, 640, 360)
	if err != nil || len(out) != 640*360*3/2 || out[100] != 100 {
		t.Fatal("HD normalization failed", err)
	}
}
