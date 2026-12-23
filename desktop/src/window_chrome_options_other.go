//go:build !windows

package main

import "github.com/wailsapp/wails/v3/pkg/application"

// windowChromeOptions 返回非 Windows 平台的窗口 chrome 配置。
// macOS / Linux 沿用既有的自绘标题栏（Frameless）行为，不启用 translucent 材质。
func windowChromeOptions() (frameless bool, translucent bool, backdrop application.BackdropType) {
	return true, false, application.Auto
}
