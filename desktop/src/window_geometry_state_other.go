//go:build !windows

package main

import "github.com/wailsapp/wails/v3/pkg/application"

// startupGeometry 在非 Windows 平台不复用窗口记忆（首启沿用默认居中尺寸）。
func startupGeometry(stored *WindowGeometry) (x, y, w, h int, ok bool) {
	return 0, 0, 0, 0, false
}

// trackWindowGeometry 在非 Windows 平台为空实现。
func (a *App) trackWindowGeometry(win *application.WebviewWindow) {}
