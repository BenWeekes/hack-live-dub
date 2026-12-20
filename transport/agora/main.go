// Native RTC transport. Media uses an inherited descriptor, never SDK stdout.
package main

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path/filepath"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	rtc "github.com/AgoraIO-Extensions/Agora-Golang-Server-SDK/v2/go_sdk/rtc"
)

const maxSessionSeconds = 180
const headerSize = 36
const maxPayload = 1280 * 720 * 3 / 2

type packet struct {
	kind             byte
	capture, present int64
	a, b             uint32
	data             []byte
}
type config struct {
	EncodedVideo bool   `json:"encoded_video"`
	StringUIDs   bool   `json:"string_uids"`
	Mode         string `json:"mode"`
	AppID        string `json:"app_id"`
	Token        string `json:"token"`
	Channel      string `json:"channel"`
	UID          string `json:"uid"`
	RemoteUID    string `json:"remote_uid"`
	MediaFD      int    `json:"media_fd"`
	Seconds      int    `json:"seconds"`
	Width        int    `json:"width"`
	Height       int    `json:"height"`
	FPS          int    `json:"fps"`
	Directory    string `json:"directory"`
}

// The fixture has Annex-B access units, no B frames, and repeated SPS/PPS.
func h264KeyFrame(data []byte) bool {
	for i := 0; i+3 < len(data); i++ {
		if data[i] == 0 && data[i+1] == 0 && data[i+2] == 1 && data[i+3]&31 == 5 {
			return true
		}
	}
	return false
}

func preservedPTS(metadata []byte) int64 {
	if len(metadata) >= 20 && string(metadata[:4]) == "LDT1" {
		capture := int64(binary.LittleEndian.Uint64(metadata[4:12]))
		stamp := int64(binary.LittleEndian.Uint64(metadata[12:20]))
		// Publishers duplicate one Unix-ms epoch in both fields. Reject damaged
		// SEI before rate limiting or forwarding it as the original clock. In
		// particular, a huge positive value can overflow nanosecond arithmetic.
		if capture == stamp && stamp >= 946684800000 && stamp < 4102444800000 {
			return stamp
		}
	}
	return -1
}

func readPacket(r io.Reader) (packet, error) {
	var p packet
	h := make([]byte, headerSize)
	if _, e := io.ReadFull(r, h); e != nil {
		return p, e
	}
	if string(h[:4]) != "LDM1" || h[5] != 0 || binary.LittleEndian.Uint16(h[6:8]) != headerSize {
		return p, errors.New("invalid media header")
	}
	p.kind = h[4]
	p.capture = int64(binary.LittleEndian.Uint64(h[8:16]))
	p.present = int64(binary.LittleEndian.Uint64(h[16:24]))
	p.a = binary.LittleEndian.Uint32(h[24:28])
	p.b = binary.LittleEndian.Uint32(h[28:32])
	n := binary.LittleEndian.Uint32(h[32:36])
	if n == 0 || n > maxPayload || (p.kind != 1 && p.kind != 2) {
		return p, errors.New("invalid media payload")
	}
	p.data = make([]byte, int(n))
	_, e := io.ReadFull(r, p.data)
	return p, e
}
func writePacket(w io.Writer, p packet) error {
	h := make([]byte, headerSize)
	copy(h, "LDM1")
	h[4] = p.kind
	binary.LittleEndian.PutUint16(h[6:8], headerSize)
	binary.LittleEndian.PutUint64(h[8:16], uint64(p.capture))
	binary.LittleEndian.PutUint64(h[16:24], uint64(p.present))
	binary.LittleEndian.PutUint32(h[24:28], p.a)
	binary.LittleEndian.PutUint32(h[28:32], p.b)
	binary.LittleEndian.PutUint32(h[32:36], uint32(len(p.data)))
	if _, e := w.Write(h); e != nil {
		return e
	}
	_, e := w.Write(p.data)
	return e
}
func plane(dst, src []byte, stride, width, height int) bool {
	if stride < width || stride > 8192 || height < 1 || len(src) < (height-1)*stride+width || len(dst) < width*height {
		return false
	}
	for row := 0; row < height; row++ {
		copy(dst[row*width:(row+1)*width], src[row*stride:row*stride+width])
	}
	return true
}

func openMedia(fd int) (*os.File, error) {
	if err := syscall.SetNonblock(fd, true); err != nil {
		return nil, err
	}
	file := os.NewFile(uintptr(fd), "media")
	if file == nil {
		return nil, errors.New("missing media descriptor")
	}
	return file, nil
}
func validateConfig(c config) error {
	if c.EncodedVideo && c.Mode != "publish" {
		return errors.New("encoded video is publish-only")
	}
	if (c.Mode != "publish" && c.Mode != "subscribe") || c.MediaFD < 3 || c.Seconds < 1 || c.Seconds > maxSessionSeconds || c.UID == c.RemoteUID {
		return errors.New("invalid bounded transport settings")
	}
	if c.Width < 2 || c.Height < 2 || c.Width > 1280 || c.Height > 720 || c.Width%2 != 0 || c.Height%2 != 0 || c.FPS < 1 || c.FPS > 30 {
		return errors.New("invalid video format")
	}
	return nil
}

func run(c config) error {
	if err := validateConfig(c); err != nil {
		return err
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	ctx, timeout := context.WithTimeout(ctx, time.Duration(c.Seconds)*time.Second)
	defer timeout()
	media, err := openMedia(c.MediaFD)
	if err != nil {
		return err
	}
	defer media.Close()
	if err := os.MkdirAll(c.Directory, 0700); err != nil {
		return err
	}
	cfg := rtc.NewAgoraServiceConfig()
	cfg.AppId = c.AppID
	cfg.UseStringUid = c.StringUIDs
	cfg.EnableVideo = true
	cfg.EnableAudioDevice = false
	cfg.AudioScenario = rtc.AudioScenarioChorus
	cfg.APMModel = 0
	cfg.LogSize = 512 // native API uses KiB despite the wrapper's byte comment
	cfg.LogPath = filepath.Join(c.Directory, "rtc.log")
	cfg.DataDir = c.Directory
	cfg.ConfigDir = c.Directory
	if ret := rtc.Initialize(cfg); ret != 0 {
		return fmt.Errorf("RTC initialize code=%d", ret)
	}
	defer rtc.Release()
	pub := rtc.NewRtcConPublishConfig()
	pub.AudioScenario = rtc.AudioScenarioChorus
	pub.AudioProfile = rtc.AudioProfileMusicHighQuality
	pub.IsPublishAudio = c.Mode == "publish"
	pub.IsPublishVideo = pub.IsPublishAudio
	if pub.IsPublishAudio {
		pub.AudioPublishType = rtc.AudioPublishTypePcm
		pub.VideoPublishType = rtc.VideoPublishTypeYuv
		if c.EncodedVideo {
			pub.VideoPublishType = rtc.VideoPublishTypeEncodedImage
		}
	} else {
		pub.AudioPublishType = rtc.AudioPublishTypeNoPublish
		pub.VideoPublishType = rtc.VideoPublishTypeNoPublish
	}
	conn := rtc.NewRtcConnection(&rtc.RtcConnectionConfig{AutoSubscribeAudio: false, AutoSubscribeVideo: false, ClientRole: rtc.ClientRoleBroadcaster, ChannelProfile: rtc.ChannelProfileLiveBroadcasting}, pub)
	if conn == nil {
		return errors.New("RTC connection construction failed")
	}
	defer conn.Release()
	var workers sync.WaitGroup
	defer func() { cancel(); conn.Disconnect(); _ = media.Close(); workers.Wait() }()
	ready := make(chan struct{}, 1)
	fatal := make(chan error, 1)
	fail := func(e error) {
		if ctx.Err() != nil {
			return
		}
		select {
		case fatal <- e:
		default:
		}
	}
	conn.RegisterObserver(&rtc.RtcConnectionObserver{
		OnUserJoined: func(_ *rtc.RtcConnection, uid string) {
			if c.Mode != "subscribe" || uid != c.RemoteUID {
				return
			}
			if code := conn.GetLocalUser().SubscribeAudio(uid); code != 0 {
				fail(fmt.Errorf("audio subscribe code=%d", code))
			}
			if code := conn.GetLocalUser().SubscribeVideo(uid, &rtc.VideoSubscriptionOptions{}); code != 0 {
				fail(fmt.Errorf("video subscribe code=%d", code))
			}
		},
		OnConnected: func(_ *rtc.RtcConnection, _ *rtc.RtcConnectionInfo, _ int) {
			select {
			case ready <- struct{}{}:
			default:
			}
		},
		OnConnectionFailure: func(_ *rtc.RtcConnection, _ *rtc.RtcConnectionInfo, code int) {
			fail(fmt.Errorf("RTC connection failure code=%d", code))
		},
		OnConnectionLost: func(_ *rtc.RtcConnection, _ *rtc.RtcConnectionInfo) { fail(errors.New("RTC connection lost")) },
	})
	var audioCount, videoCount, acceptedSamples, droppedVideo atomic.Uint64
	var limiter frameLimiter
	var limitedVideo atomic.Uint64
	audioQueue := make(chan packet, 256)
	videoQueue := make(chan packet, 3)
	enqueue := func(p packet) {
		if ctx.Err() != nil {
			return
		}
		if p.kind == 1 {
			select {
			case audioQueue <- p:
			default:
				fail(errors.New("receive audio queue full"))
			}
			return
		}
		select {
		case videoQueue <- p:
			return
		default:
		}
		select {
		case <-videoQueue:
			droppedVideo.Add(1)
		default:
		}
		select {
		case videoQueue <- p:
		default:
			droppedVideo.Add(1)
		}
	}
	if c.Mode == "subscribe" {
		conn.GetLocalUser().SetPlaybackAudioFrameBeforeMixingParameters(1, 48000)
		conn.RegisterAudioFrameObserver(&rtc.AudioFrameObserver{OnPlaybackAudioFrameBeforeMixing: func(_ *rtc.LocalUser, _ string, uid string, f *rtc.AudioFrame, _ rtc.VadState, _ *rtc.AudioFrame) bool {
			if uid != c.RemoteUID || f == nil {
				return true
			}
			if f.SamplesPerSec != 48000 || f.Channels != 1 || f.BytesPerSample != 2 || len(f.Buffer) > 19200 {
				fail(errors.New("unsupported received PCM"))
				return false
			}
			data := append([]byte(nil), f.Buffer...)
			audioPTS := f.PresentTimeMs
			if audioPTS == 0 {
				audioPTS = -1
			}
			enqueue(packet{1, f.RenderTimeMs, audioPTS, uint32(f.SamplesPerSec), uint32(f.Channels), data})
			audioCount.Add(1)
			return true
		}}, 0, nil)
		conn.RegisterVideoFrameObserver(&rtc.VideoFrameObserver{OnFrame: func(_ string, uid string, f *rtc.VideoFrame) bool {
			if uid != c.RemoteUID || f == nil {
				return true
			}
			originalPTS := preservedPTS(f.MetadataBuffer)
			admissionPTS := f.RenderTimeMs
			if originalPTS >= 0 {
				admissionPTS = originalPTS
			}
			if !limiter.allow(admissionPTS, time.Now().UnixNano(), c.FPS) {
				limitedVideo.Add(1)
				return true
			}
			data, err := normalizeFrame(f.YBuffer, f.UBuffer, f.VBuffer, f.YStride, f.UStride, f.VStride, f.Width, f.Height, int(f.Rotation), c.Width, c.Height)
			if err != nil {
				fail(err)
				return false
			}
			w, h := c.Width, c.Height
			enqueue(packet{2, f.RenderTimeMs, originalPTS, uint32(w), uint32(h), data})
			videoCount.Add(1)
			return true
		}})
		workers.Add(1)
		go func() {
			defer workers.Done()
			write := func(p packet) bool {
				if err := writePacket(media, p); err != nil {
					fail(err)
					return false
				}
				return true
			}
			for {
				select {
				case <-ctx.Done():
					return
				default:
				}
				// Service audio first, without letting video occupy its budget.
				select {
				case p := <-audioQueue:
					if !write(p) {
						return
					}
					continue
				default:
				}
				select {
				case p := <-audioQueue:
					if !write(p) {
						return
					}
				case p := <-videoQueue:
					if !write(p) {
						return
					}
				case <-ctx.Done():
					return
				}
			}
		}()
	}

	if ret := conn.Connect(c.Token, c.Channel, c.UID); ret != 0 {
		return fmt.Errorf("RTC connect code=%d", ret)
	}
	select {
	case <-ready:
	case e := <-fatal:
		return e
	case <-time.After(15 * time.Second):
		return errors.New("RTC connection timeout")
	case <-ctx.Done():
		return ctx.Err()
	}
	if c.Mode == "publish" {
		if ret := conn.SetVideoEncoderConfiguration(&rtc.VideoEncoderConfiguration{CodecType: rtc.VideoCodecTypeH264, Width: c.Width, Height: c.Height, Framerate: c.FPS, Bitrate: 1200, MinBitrate: 500, OrientationMode: rtc.OrientationModeFixedLandscape}); ret != 0 {
			return fmt.Errorf("encoder setup code=%d", ret)
		}
		if ret := conn.PublishAudio(); ret != 0 {
			return fmt.Errorf("publish audio code=%d", ret)
		}
		if ret := conn.PublishVideo(); ret != 0 {
			return fmt.Errorf("publish video code=%d", ret)
		}
		workers.Add(1)
		go func() {
			defer workers.Done()
			for {
				p, e := readPacket(media)
				if e != nil {
					fail(e)
					return
				}
				select {
				case <-ctx.Done():
					return
				default:
				}
				if p.capture < 0 || p.present < 0 || p.capture != p.present {
					fail(errors.New("publisher clock fields must share the presentation epoch"))
					return
				}
				var ret int
				if p.kind == 1 {
					if p.a != 48000 || p.b != 1 || len(p.data)%960 != 0 {
						fail(errors.New("publish requires mono 48 kHz PCM in 10 ms units"))
						return
					}
					ret = conn.PushAudioPcmData(p.data, 48000, 1, p.present)
				} else {
					if int(p.a) != c.Width || int(p.b) != c.Height || (!c.EncodedVideo && len(p.data) != c.Width*c.Height*3/2) {
						fail(errors.New("publish video format changed"))
						return
					}
					metadata := make([]byte, 20)
					copy(metadata, "LDT1")
					binary.LittleEndian.PutUint64(metadata[4:12], uint64(p.capture))
					binary.LittleEndian.PutUint64(metadata[12:20], uint64(p.present))
					if c.EncodedVideo {
						frameType := rtc.VideoFrameTypeDeltaFrame
						if h264KeyFrame(p.data) {
							frameType = rtc.VideoFrameTypeKeyFrame
						}
						ret = conn.PushVideoEncodedData(p.data, &rtc.EncodedVideoFrameInfo{CodecType: rtc.VideoCodecTypeH264, Width: c.Width, Height: c.Height, FramesPerSecond: c.FPS, FrameType: frameType, CaptureTimeMs: p.capture, DecodeTimeMs: p.capture, PresentTimeMs: p.present, SeiData: metadata})
						// Encoded sender returns a boolean, unlike raw/PCM zero-success APIs.
						if ret == 1 {
							ret = 0
						} else if ret == 0 {
							ret = -1
						}
					} else {
						ret = conn.PushVideoFrame(&rtc.ExternalVideoFrame{MetadataBuffer: metadata, Type: rtc.VideoBufferRawData, Format: rtc.VideoPixelI420, Buffer: p.data, Stride: int(p.a), Height: int(p.b), Timestamp: p.capture, ColorSpace: rtc.ColorSpaceType{PrimariesId: 1, TransferId: 1, MatrixId: 1, RangeId: 1}})
					}
				}
				if ret != 0 {
					fail(fmt.Errorf("media send code=%d", ret))
					return
				}
				if p.kind == 1 {
					acceptedSamples.Add(uint64(len(p.data) / 2))
					audioCount.Add(1)
				} else {
					videoCount.Add(1)
				}

			}
		}()
	}
	fmt.Fprintf(os.Stderr, "ready mode=%s\n", c.Mode)
	var result error
	select {
	case e := <-fatal:
		if !errors.Is(e, io.EOF) {
			result = e
		} else {
			// Normal publisher EOF follows all complete IPC packets. Allow the
			// SDK one bounded interval to send its accepted tail before leaving.
			select {
			case <-time.After(time.Second):
			case <-ctx.Done():
			}
		}
	case <-ctx.Done():
	}
	cancel()
	_ = media.Close()
	summary, _ := json.Marshal(map[string]interface{}{"mode": c.Mode, "audio_packets": audioCount.Load(), "video_frames": videoCount.Load(), "accepted_audio_samples": acceptedSamples.Load(), "dropped_video_frames": droppedVideo.Load(), "rate_limited_video_frames": limitedVideo.Load(), "clean": result == nil})
	fmt.Fprintf(os.Stderr, "accepted %s\n", summary)
	return result
}
func main() {
	path := flag.String("config", "", "private JSON configuration path")
	flag.Parse()
	if *path == "" {
		fmt.Fprintln(os.Stderr, "--config required")
		os.Exit(2)
	}
	f, e := os.Open(*path)
	if e != nil {
		fmt.Fprintln(os.Stderr, "configuration unavailable")
		os.Exit(2)
	}
	var c config
	d := json.NewDecoder(io.LimitReader(f, 16384))
	d.DisallowUnknownFields()
	e = d.Decode(&c)
	f.Close()
	if e != nil {
		fmt.Fprintln(os.Stderr, "configuration invalid")
		os.Exit(2)
	}
	if e = run(c); e != nil {
		fmt.Fprintf(os.Stderr, "transport stopped: %v\n", e)
		os.Exit(1)
	}
}
