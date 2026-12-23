//go:build windows

package main

import (
	"strconv"
	"strings"

	"github.com/wailsapp/wails/v3/pkg/application"
	"golang.org/x/sys/windows/registry"
)

// micaBackdropMinBuild 是支持 Mica / BackdropTypes 的最低 Windows 构建号（Windows 11 22621）。
const micaBackdropMinBuild = 22621

// micaSupported 报告当前系统是否为支持 Mica 背景的 Windows 11（build ≥ 22621）。
// 低版本回退为不透明背景，避免 translucent 窗口在旧系统上边缘异常。
func micaSupported() bool {
	const path = `SOFTWARE\Microsoft\Windows NT\CurrentVersion`
	sk, err := registry.OpenKey(registry.LOCAL_MACHINE, path, registry.QUERY_VALUE)
	if err != nil {
		return false
	}
	defer sk.Close()
	build, _, err := sk.GetStringValue("CurrentBuildNumber")
	if err != nil {
		return false
	}
	n, convErr := strconv.Atoi(strings.TrimSpace(build))
	return convErr == nil && n >= micaBackdropMinBuild
}

// windowChromeOptions 返回平台相关的窗口 chrome 配置：
// 仅 Windows 使用自绘标题栏（Frameless），Win11 22621+ 叠加 Mica 背景材质。
func windowChromeOptions() (frameless bool, translucent bool, backdrop application.BackdropType) {
	if !micaSupported() {
		return true, false, application.Auto
	}
	return true, true, application.Mica
}
