package main

import "time"

// maximisedSyncInterval 是窗口最大化状态的轮询周期。Wails 没有「最大化」事件
// （只有 WindowRestore / WindowMinimise），而最大化可由三键、双击拖拽区或系统
// 菜单触发，因此用轻量轮询覆盖所有路径。
const maximisedSyncInterval = 300 * time.Millisecond

// startMaximisedSync 周期性把真实最大化状态注入前端：
//   - documentElement.dataset.maximized 供 CSS 适配（如标题栏留白）；
//   - window.__YDSZ_DESKTOP_SET_MAXIMISED__(bool) 供 React 切换三键图标。
//
// 只在状态变化时注入，避免无谓 ExecJS；窗口被替换或应用退出后退出循环。
func (a *App) startMaximisedSync() {
	win := a.window
	if win == nil {
		return
	}
	go func() {
		last := -1 // -1 未知，0/1 已注入
		for {
			time.Sleep(maximisedSyncInterval)
			a.mu.Lock()
			quitting := a.quitting
			current := a.window
			a.mu.Unlock()
			if quitting || current != win {
				return
			}
			state := 0
			if win.IsMaximised() {
				state = 1
			}
			if state == last {
				continue
			}
			last = state
			win.ExecJS(maximisedStateJS(state == 1))
		}
	}()
}

// maximisedStateJS 构造一次状态注入脚本。抽成纯函数便于测试断言。
func maximisedStateJS(maximised bool) string {
	flag := "false"
	if maximised {
		flag = "true"
	}
	return `(function(){document.documentElement.setAttribute("data-maximized","` + flag +
		`");if(typeof window.__YDSZ_DESKTOP_SET_MAXIMISED__==="function"){window.__YDSZ_DESKTOP_SET_MAXIMISED__(` + flag + `);}})();`
}
