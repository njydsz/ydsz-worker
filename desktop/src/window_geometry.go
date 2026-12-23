package main

import "math"

// 首启窗口默认几何（单位：逻辑像素 / DIP，与 Wails WebviewWindowOptions 的
// Width/Height 一致）。策略参考主流桌面软件：取主屏幕「可用区域」（工作区，
// 已扣除任务栏 / Dock）的一个比例并限制在合理区间，避免高分屏小工作区首启即
// 占满整屏、或小屏溢出。平台相关的取值见 window_geometry_{windows,other}.go。
const (
	defaultWinMinWidth  = 1024
	defaultWinMaxWidth  = 1440
	defaultWinMinHeight = 640
	defaultWinMaxHeight = 900

	// 工作区占比：宽 3/4、高 21/25。
	defaultWinWidthRatio  = 0.75
	defaultWinHeightRatio = 0.84

	// 拿不到屏幕信息时的兜底尺寸。
	fallbackWinWidth  = 1200
	fallbackWinHeight = 800
)

// clampInt 将 v 限制在 [lo, hi]。
func clampInt(v, lo, hi int) int {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

// computeDefaultSize 按工作区逻辑尺寸（DIP）计算首启窗口尺寸。
// workW / workH 为扣除任务栏后的主屏幕可用区域；任一值非法时返回兜底尺寸。
func computeDefaultSize(workW, workH float64) (width, height int) {
	if workW < defaultWinMinWidth || workH < defaultWinMinHeight {
		return fallbackWinWidth, fallbackWinHeight
	}
	width = clampInt(int(math.Round(workW*defaultWinWidthRatio)), defaultWinMinWidth, defaultWinMaxWidth)
	height = clampInt(int(math.Round(workH*defaultWinHeightRatio)), defaultWinMinHeight, defaultWinMaxHeight)
	return width, height
}
