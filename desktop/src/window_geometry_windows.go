//go:build windows

package main

import (
	"log"

	"github.com/wailsapp/wails/v3/pkg/w32"
)

// defaultWindowGeometry 返回 Windows 首启窗口的默认尺寸（逻辑像素 / DIP）。
// 取主显示器工作区（RcWork 已扣除任务栏）按 DPI 换算到逻辑像素后计算比例尺寸；
// 多显示器环境下以主屏幕为准，配合 InitialPosition=WindowCentered 保证居中。
func defaultWindowGeometry() (width, height int) {
	screens, err := w32.GetAllScreens()
	if err != nil {
		log.Printf("枚举显示器失败，使用默认窗口尺寸: %v", err)
		return fallbackWinWidth, fallbackWinHeight
	}
	for _, s := range screens {
		if !s.IsPrimary {
			continue
		}
		scale := float64(s.ScaleFactor)
		if scale <= 0 {
			scale = 1
		}
		workW := float64(s.RcWork.Right-s.RcWork.Left) / scale
		workH := float64(s.RcWork.Bottom-s.RcWork.Top) / scale
		w, h := computeDefaultSize(workW, workH)
		log.Printf("主显示器工作区 %.0f×%.0f DPI（缩放 %.2f），首启窗口 %d×%d", workW, workH, scale, w, h)
		return w, h
	}
	return fallbackWinWidth, fallbackWinHeight
}
