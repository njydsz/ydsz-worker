//go:build windows

package main

import (
	"testing"

	"github.com/wailsapp/wails/v3/pkg/w32"
)

func TestValidStoredGeometrySize(t *testing.T) {
	cases := []struct {
		w, h int
		ok   bool
	}{
		{defaultWinMinWidth, defaultWinMinHeight, true},
		{defaultWinMaxWidth, defaultWinMaxHeight, true},
		{1920, 1080, true},
		{defaultWinMinWidth - 1, 700, false},
		{1440, defaultWinMinHeight - 1, false},
		{0, 0, false},
	}
	for _, c := range cases {
		if got := validStoredGeometrySize(c.w, c.h); got != c.ok {
			t.Fatalf("validStoredGeometrySize(%d,%d) = %v, want %v", c.w, c.h, got, c.ok)
		}
	}
}

func TestRectsIntersectRequiresHalfOverlap(t *testing.T) {
	g := &WindowGeometry{X: 100, Y: 100, Width: 800, Height: 600}
	screen := w32.RECT{Left: 0, Top: 0, Right: 1920, Bottom: 1080}
	if !rectsIntersect(g, screen) {
		t.Fatal("fully visible window should intersect")
	}
	offscreen := w32.RECT{Left: 5000, Top: 5000, Right: 6000, Bottom: 6000}
	if rectsIntersect(g, offscreen) {
		t.Fatal("far-away window must not intersect")
	}
	mostlyOff := w32.RECT{Left: 900, Top: 700, Right: 1920, Bottom: 1080}
	if rectsIntersect(g, mostlyOff) {
		t.Fatal("window less than half visible should be rejected")
	}
}
