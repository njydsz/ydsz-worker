//go:build windows

package main

import (
	"log"
	"time"

	"github.com/wailsapp/wails/v3/pkg/application"
	"github.com/wailsapp/wails/v3/pkg/events"
	"github.com/wailsapp/wails/v3/pkg/w32"
)

// geometrySaveDebounce 合并移动 / 缩放事件，避免每个像素都写盘。
const geometrySaveDebounce = 500 * time.Millisecond

// validStoredGeometrySize 过滤明显失真 / 过期的记忆尺寸。上限取 2 倍首启钳制区间，
// 兼容更大屏幕；超过则宁可弃用记忆重新居中。
func validStoredGeometrySize(w, h int) bool {
	return w >= defaultWinMinWidth && w <= defaultWinMaxWidth*2 &&
		h >= defaultWinMinHeight && h <= defaultWinMaxHeight*2
}

// startupGeometry 校验记忆中的窗口矩形是否仍落在某块屏幕上；有效时返回该矩形。
// 宽高低于下限、或所有屏幕都不包含它（例如显示器已拔除）时视为无效。
func startupGeometry(stored *WindowGeometry) (x, y, w, h int, ok bool) {
	if stored == nil || !validStoredGeometrySize(stored.Width, stored.Height) {
		return 0, 0, 0, 0, false
	}
	screens, err := w32.GetAllScreens()
	if err != nil || len(screens) == 0 {
		return 0, 0, 0, 0, false
	}
	for _, s := range screens {
		rect := s.RcWork
		// 与工作区有交集即可复用（至少一半面积可见，避免贴边看不见）。
		if !rectsIntersect(stored, rect) {
			continue
		}
		return stored.X, stored.Y, stored.Width, stored.Height, true
	}
	return 0, 0, 0, 0, false
}

// rectsIntersect 判断存储矩形与屏幕工作区是否有重叠。
func rectsIntersect(g *WindowGeometry, r w32.RECT) bool {
	left := maxInt(g.X, int(r.Left))
	top := maxInt(g.Y, int(r.Top))
	right := minInt(g.X+g.Width, int(r.Right))
	bottom := minInt(g.Y+g.Height, int(r.Bottom))
	if right <= left || bottom <= top {
		return false
	}
	overlap := (right - left) * (bottom - top)
	return overlap*2 >= g.Width*g.Height
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

// trackWindowGeometry 在主窗口移动 / 缩放后保存位置尺寸（最大化与最小化不记）。
// 回调由 Wails 在主线程派发，因此 Position/Size 可直接读取。
func (a *App) trackWindowGeometry(win *application.WebviewWindow) {
	if win == nil {
		return
	}
	last := time.Now().Add(-geometrySaveDebounce)
	save := func() {
		if time.Since(last) < geometrySaveDebounce {
			return
		}
		last = time.Now()
		if win.IsMaximised() || win.IsMinimised() {
			return
		}
		x, y := win.Position()
		w, h := win.Size()
		next := a.store.get()
		next.Window = &WindowGeometry{X: x, Y: y, Width: w, Height: h}
		if _, err := a.SaveSettings(next); err != nil {
			log.Printf("保存窗口几何失败: %v", err)
		}
	}
	onChange := func(*application.WindowEvent) { save() }
	win.OnWindowEvent(events.Windows.WindowDidMove, onChange)
	win.OnWindowEvent(events.Windows.WindowDidResize, onChange)
}
