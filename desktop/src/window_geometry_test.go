package main

import "testing"

func TestComputeDefaultSizeUsesWorkspaceRatios(t *testing.T) {
	w, h := computeDefaultSize(1920, 1080)
	if w != 1440 || h != 900 {
		t.Fatalf("1920x1080 workspace => %dx%d, want 1440x900", w, h)
	}
}

func TestComputeDefaultSizeClampsSmallAndLarge(t *testing.T) {
	cases := []struct {
		workW, workH int
		wantW, wantH int
	}{
		{1366, 768, 1025, 645},
		{2560, 1440, 1440, 900},
		{1280, 720, 1024, 640}, // 宽高均低于下限时仍按比例钳制到下界
	}
	for _, c := range cases {
		w, h := computeDefaultSize(float64(c.workW), float64(c.workH))
		if w != c.wantW || h != c.wantH {
			t.Fatalf("%dx%d => %dx%d, want %dx%d", c.workW, c.workH, w, h, c.wantW, c.wantH)
		}
	}
}

func TestComputeDefaultSizeFallsBackOnTinyWorkspace(t *testing.T) {
	w, h := computeDefaultSize(800, 600)
	if w != fallbackWinWidth || h != fallbackWinHeight {
		t.Fatalf("tiny workspace => %dx%d, want fallback %dx%d", w, h, fallbackWinWidth, fallbackWinHeight)
	}
}
