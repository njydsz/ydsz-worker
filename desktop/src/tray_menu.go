package main

import (
	"log"
	"runtime"

	"github.com/wailsapp/wails/v3/pkg/application"
)

// 托盘菜单文案（产品主语言为中文，与启动页设置面板一致）。
const (
	trayOpen        = "打开主窗口"
	trayPreferences = "偏好设置…"
	trayAutostart   = "开机自动启动"
	trayMinimize    = "最小化到托盘"
	traySleep       = "防止系统休眠"
	trayCloseQuit   = "关闭窗口时退出"
	trayTitlebar    = "使用系统标题栏（重启生效）"
	trayQuit        = "退出"
)

// trayMenuConfig 描述哪些菜单项在当前平台可见。
type trayMenuConfig struct {
	// ShowCloseOnClose：macOS 点关闭按系统习惯保留 Dock 图标（应用继续运行），
	// 因此「关闭窗口时退出」只在 Windows / Linux 提供。
	ShowCloseOnClose bool
	// ShowSystemTitlebar：仅 Windows 有自绘/系统标题栏之分。
	ShowSystemTitlebar bool
}

func trayMenuConfigFor(goos string) trayMenuConfig {
	return trayMenuConfig{
		ShowCloseOnClose:   goos != "darwin",
		ShowSystemTitlebar: goos == "windows",
	}
}

// setupTray 装配托盘菜单：快捷入口 + 与设置面板同源的偏好开关 + 退出。
// 勾选即时生效并跨重启保留（写入 desktop-settings.json）。
func setupTray(app *application.App, win, settingsWin *application.WebviewWindow, api *App, appName string) {
	tray := app.SystemTray.New()
	applyTrayIcon(tray)
	tray.SetTooltip(appName)

	cfg := trayMenuConfigFor(runtime.GOOS)

	menu := application.NewMenu()
	openItem := menu.Add(trayOpen)
	openItem.OnClick(func(*application.Context) { api.showWindow() })
	prefsItem := menu.Add(trayPreferences)
	prefsItem.OnClick(func(*application.Context) {
		if settingsWin != nil {
			settingsWin.Show()
			settingsWin.Focus()
		}
	})

	menu.AddSeparator()

	var autoItem, minimizeItem, sleepItem, closeItem, titlebarItem *application.MenuItem

	// update 读取当前设置、应用变更并保存；保存失败时回滚为已持久化状态。
	update := func(mutate func(*Settings)) {
		next := api.store.get()
		mutate(&next)
		saved, err := api.SaveSettings(next)
		if err != nil {
			log.Printf("保存桌面偏好失败: %v", err)
			saved = api.store.get()
		}
		autoItem.SetChecked(saved.Autostart)
		minimizeItem.SetChecked(saved.MinimizeToTray)
		sleepItem.SetChecked(saved.PreventSleep)
		closeItem.SetChecked(saved.CloseOnClose)
		titlebarItem.SetChecked(saved.SystemTitlebar)
	}

	autoItem = menu.AddCheckbox(trayAutostart, api.store.get().Autostart)
	autoItem.OnClick(func(*application.Context) {
		update(func(s *Settings) { s.Autostart = !s.Autostart })
	})
	minimizeItem = menu.AddCheckbox(trayMinimize, api.store.get().MinimizeToTray)
	minimizeItem.OnClick(func(*application.Context) {
		update(func(s *Settings) { s.MinimizeToTray = !s.MinimizeToTray })
	})
	sleepItem = menu.AddCheckbox(traySleep, api.store.get().PreventSleep)
	sleepItem.OnClick(func(*application.Context) {
		update(func(s *Settings) { s.PreventSleep = !s.PreventSleep })
	})
	closeItem = menu.AddCheckbox(trayCloseQuit, api.store.get().CloseOnClose)
	if cfg.ShowCloseOnClose {
		closeItem.OnClick(func(*application.Context) {
			update(func(s *Settings) { s.CloseOnClose = !s.CloseOnClose })
		})
	} else {
		closeItem.SetHidden(true)
	}
	titlebarItem = menu.AddCheckbox(trayTitlebar, api.store.get().SystemTitlebar)
	if cfg.ShowSystemTitlebar {
		titlebarItem.OnClick(func(*application.Context) {
			update(func(s *Settings) { s.SystemTitlebar = !s.SystemTitlebar })
		})
	} else {
		titlebarItem.SetHidden(true)
	}

	menu.AddSeparator()
	quitItem := menu.Add(trayQuit)
	quitItem.OnClick(func(*application.Context) { api.requestQuit() })

	tray.SetMenu(menu)
	// mac 菜单栏习惯：左击直接打开菜单（含偏好入口）；Windows / Linux 保留
	// 左键显示主窗口、右键打开菜单。
	if runtime.GOOS == "darwin" {
		tray.OnClick(func() { tray.OpenMenu() })
	} else {
		tray.OnClick(func() { api.showWindow() })
	}
	tray.OnRightClick(func() { tray.ShowMenu() })
	tray.OnDoubleClick(func() { api.toggleMainWindow() })
}
