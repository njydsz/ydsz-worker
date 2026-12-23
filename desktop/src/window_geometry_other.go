//go:build !windows

package main

// defaultWindowGeometry 返回非 Windows 平台的首启窗口尺寸。
// macOS / Linux 沿用既有固定尺寸（居中显示），与历史行为一致。
func defaultWindowGeometry() (width, height int) {
	return fallbackWinWidth, fallbackWinHeight
}
