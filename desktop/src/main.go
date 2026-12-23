package main

import (
	"context"
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"os/exec"
	"runtime"
	"sync"
	"time"

	"github.com/wailsapp/wails/v3/pkg/application"
	"github.com/wailsapp/wails/v3/pkg/events"
)

//go:embed assets/*
var assets embed.FS

// singleInstanceID 单实例标识：重复启动时把已有窗口前置而不是再拉起一个进程。
const singleInstanceID = "com.ydszworker.desktop"

// App is the Wails service bound to the shell UI.
type App struct {
	app            *application.App
	window         *application.WebviewWindow
	settingsWindow *application.WebviewWindow
	store          *settingsStore
	sleep          *sleepGuard
	cmd            *exec.Cmd
	mu             sync.Mutex
	quitting       bool

	drops          dropServer
	ownsListenPort bool

	bootMu  sync.Mutex
	booting bool
}

func (a *App) ServiceName() string { return "desktop" }

func (a *App) ServiceStartup(context.Context, application.ServiceOptions) error { return nil }

func (a *App) ServiceShutdown() error {
	a.sleep.stop()
	a.mu.Lock()
	cmd := a.cmd
	a.cmd = nil
	ownsPort := a.ownsListenPort
	a.ownsListenPort = false
	a.mu.Unlock()
	stopYdsz(cmd)
	if ownsPort {
		clearDesktopPort()
	}
	return nil
}

func (a *App) GetSettings() Settings {
	return a.store.get()
}

func (a *App) GetSettingsStatus() (Settings, error) {
	s := a.store.get()
	if a.app == nil {
		return s, nil
	}
	status, err := a.app.Autostart.Status()
	if err != nil {
		return s, fmt.Errorf("read autostart status: %w", err)
	}
	if s.Autostart != status.Enabled {
		s.Autostart = status.Enabled
		if err := a.store.save(s); err != nil {
			return s, err
		}
	}
	return s, nil
}

func (a *App) SaveSettings(next Settings) (Settings, error) {
	cur, err := a.GetSettingsStatus()
	if err != nil {
		return cur, err
	}
	autostart, err := a.setAutostart(next.Autostart)
	if err != nil {
		return cur, err
	}
	if err := a.sleep.set(next.PreventSleep); err != nil {
		if _, rollbackErr := a.setAutostart(cur.Autostart); rollbackErr != nil {
			log.Printf("rollback autostart after sleep prevention failure: %v", rollbackErr)
		}
		return cur, err
	}
	next.Autostart = autostart
	if err := a.store.save(next); err != nil {
		return cur, err
	}
	saved := a.store.get()
	a.applyDashboardPrefs(saved)
	return saved, nil
}

func (a *App) ShowMain() {
	a.showWindow()
}

func (a *App) HideSettings() {
	if a.settingsWindow == nil {
		return
	}
	a.settingsWindow.Hide()
}

func (a *App) Quit() {
	a.requestQuit()
}

func (a *App) setAutostart(on bool) (bool, error) {
	if a.app == nil {
		return false, fmt.Errorf("autostart is unavailable before the application starts")
	}
	if on {
		if err := a.app.Autostart.Enable(); err != nil {
			return false, fmt.Errorf("enable autostart: %w", err)
		}
	} else if err := a.app.Autostart.Disable(); err != nil {
		return false, fmt.Errorf("disable autostart: %w", err)
	}
	status, err := a.app.Autostart.Status()
	if err != nil {
		return false, fmt.Errorf("read autostart status: %w", err)
	}
	if status.Enabled != on {
		return status.Enabled, fmt.Errorf("autostart state did not update")
	}
	return status.Enabled, nil
}

func (a *App) applyDashboardPrefs(s Settings) {
	if a.window == nil {
		return
	}
	js := fmt.Sprintf(
		`(function(){try{localStorage.setItem('ydsz:ui-locale',%s);}catch(e){}})();`,
		jsonString(string(s.Locale)),
	)
	// 供前端「关于」展示本机环境：日志 / 数据目录（仅桌面壳运行时有值）。
	if support, err := json.Marshal(a.GetSupportInfo()); err == nil {
		js += fmt.Sprintf(
			`(function(){try{localStorage.setItem('ydsz:support',%s);}catch(e){}})();`,
			jsonString(string(support)),
		)
	}
	a.window.ExecJS(js)
}

func jsonString(s string) string {
	b, _ := json.Marshal(s)
	return string(b)
}

func (a *App) setStatus(msg string) {
	if a.app == nil {
		return
	}
	a.app.Event.Emit("desktop:status", msg)
}

// fail 上报启动/运行故障：既刷新状态文案，也广播 desktop:failed，
// 让启动页进入诊断态（展示错误详情 + 日志位置 + 重试）。
func (a *App) fail(msg string) {
	a.setStatus(msg)
	if a.app == nil {
		return
	}
	a.app.Event.Emit("desktop:failed", msg)
}

// failedPayload 是 desktop:failed 事件的载荷：错误信息 + 环境自检 + 目标站点。
// 自检只在「服务已启动但连不上」类故障（waitHealth 超时）附带。
type failedPayload struct {
	Message     string `json:"message"`
	Diagnostics string `json:"diagnostics"`
	Target      string `json:"target"`
}

// failWithDiagnostics 在等待健康检查失败时收集本机回环 / 端口 / 防火墙证据，
// 帮助区分「服务没起来」与「回环被安全软件拦截」。
func (a *App) failWithDiagnostics(msg, target string, port int) {
	a.setStatus(msg)
	if a.app == nil {
		return
	}
	a.app.Event.Emit("desktop:failed", failedPayload{
		Message:     msg,
		Diagnostics: collectLoopbackDiagnostics(port),
		Target:      target,
	})
}

// SupportInfo 供启动诊断面板展示本机环境（日志与数据目录）。
type SupportInfo struct {
	LogPath string `json:"logPath"`
	DataDir string `json:"dataDir"`
}

func (a *App) GetSupportInfo() SupportInfo {
	return SupportInfo{LogPath: shellLogPath(), DataDir: ydszHome()}
}

// RetryBoot 供用户在启动失败后重试；boot 自身保证不并发执行。
func (a *App) RetryBoot() {
	go a.boot()
}

func (a *App) boot() {
	a.bootMu.Lock()
	if a.booting {
		a.bootMu.Unlock()
		return
	}
	a.booting = true
	a.bootMu.Unlock()
	defer func() {
		a.bootMu.Lock()
		a.booting = false
		a.bootMu.Unlock()
	}()

	locale := LocaleEN
	if a.store != nil {
		locale = a.store.get().Locale
	}
	if url := os.Getenv("YDSZ_DESKTOP_URL"); url != "" {
		a.setStatus(desktopText(locale, copyStatusConnecting))
		if err := waitHealth(locale, url, 60*time.Second); err != nil {
			a.failWithDiagnostics(err.Error(), url, portFromURL(url))
			return
		}
		a.showDashboard(url)
		return
	}
	a.setStatus(desktopText(locale, copyStatusCheckingRuntime))
	if err := ensurePortable(locale, a.setStatus); err != nil {
		a.fail(err.Error())
		return
	}
	root := portableDir()
	a.mu.Lock()
	stopYdsz(a.cmd)
	a.cmd = nil
	a.mu.Unlock()
	host, preferred := resolveListen()
	if existing := findRunningDashboard(host, preferred); existing != "" {
		a.setStatus(desktopText(locale, copyStatusUsingExisting))
		if err := waitHealth(locale, existing, 30*time.Second); err != nil {
			a.failWithDiagnostics(err.Error(), existing, preferred)
			return
		}
		a.showDashboard(existing)
		return
	}
	port, err := chooseFreePort(host, preferred)
	if err != nil {
		var busy noFreePortError
		var bind cannotBindError
		switch {
		case errors.As(err, &busy):
			a.fail(desktopText(locale, copyErrorNoFreePort, busy.From, busy.To))
		case errors.As(err, &bind):
			a.fail(desktopText(locale, copyErrorCannotBind, bind.Host, bind.Port, bind.Err.Error()))
		default:
			a.fail(err.Error())
		}
		return
	}
	a.mu.Lock()
	cmd, err := startYdsz(root, port)
	a.cmd = cmd
	a.mu.Unlock()
	if err != nil {
		a.fail(err.Error())
		return
	}
	base := dashboardURL(host, port)
	a.setStatus(desktopText(locale, copyStatusStartingService))
	if err := waitHealth(locale, base, 2*time.Minute); err != nil {
		a.failWithDiagnostics(err.Error(), base, port)
		return
	}
	if err := writeDesktopPort(port); err != nil {
		log.Printf("desktop port: %v", err)
	} else {
		a.mu.Lock()
		a.ownsListenPort = true
		a.mu.Unlock()
	}
	a.showDashboard(base)
}

func (a *App) showDashboard(base string) {
	if a.window == nil {
		return
	}
	a.window.SetURL(base)
	a.scheduleDragOverlay()
	s := a.store.get()
	go func() {
		time.Sleep(800 * time.Millisecond)
		a.applyDashboardPrefs(s)
	}()
	a.setStatus(desktopText(s.Locale, copyStatusReady))
	if a.app != nil {
		a.app.Event.Emit("desktop:ready", base)
	}
}

func (a *App) hideToTray() {
	if a.window == nil {
		return
	}
	a.window.Hide()
}

func (a *App) showWindow() {
	if a.window == nil {
		return
	}
	if a.window.IsMinimised() {
		a.window.UnMinimise()
	}
	a.window.Show()
	a.window.Focus()
}

func (a *App) toggleMainWindow() {
	if a.window == nil {
		return
	}
	if a.window.IsVisible() && !a.window.IsMinimised() {
		a.hideToTray()
		return
	}
	a.showWindow()
}

func (a *App) installDragOverlay() {
	if a.window == nil {
		return
	}
	a.window.ExecJS(dragOverlayJS())
	a.window.ExecJS(fileDropJS())
}

func (a *App) scheduleDragOverlay() {
	go func() {
		for range 40 {
			time.Sleep(250 * time.Millisecond)
			a.installDragOverlay()
			a.installExternalLinks()
		}
	}()
}

func (a *App) requestQuit() {
	a.mu.Lock()
	a.quitting = true
	a.mu.Unlock()
	if a.app != nil {
		a.app.Quit()
	}
}

func main() {
	if logFile := setupShellLog(); logFile != nil {
		defer func() { _ = logFile.Close() }()
	}
	store := &settingsStore{cur: loadSettings()}
	appName := localizedAppName(store.get().Locale)
	api := &App{
		store: store,
		sleep: &sleepGuard{},
	}

	app := application.New(application.Options{
		Name:        "YdszWorker",
		Description: "YdszWorker desktop",
		Icon:        appIcon(),
		Services: []application.Service{
			application.NewService(api),
		},
		Assets: application.AssetOptions{
			Handler: application.BundledAssetFileServer(assets),
		},
		// 单实例：重复启动只把已有窗口前置，避免多起一个本地服务进程。
		SingleInstance: &application.SingleInstanceOptions{
			UniqueID: singleInstanceID,
			OnSecondInstanceLaunch: func(application.SecondInstanceData) {
				api.showWindow()
			},
		},
		Windows: application.WindowsOptions{
			DisableQuitOnLastWindowClosed: true,
		},
		Linux: application.LinuxOptions{
			DisableQuitOnLastWindowClosed: true,
		},
		Mac: application.MacOptions{
			ApplicationShouldTerminateAfterLastWindowClosed: false,
		},
	})
	api.app = app
	attachOpenURLEventListener(app, api.OpenExternal)
	attachFileDropEventListener(app, api)
	app.Event.OnApplicationEvent(events.Common.ApplicationStarted, func(_ *application.ApplicationEvent) {
		applyAppIcon(app)
	})

	// 首启几何：按主屏幕工作区比例取值并居中（Windows），其余平台沿用默认尺寸；
	// Windows 可在设置中回退到系统原生标题栏（重启生效）。
	chromeFrameless, chromeTranslucent, chromeBackdrop := windowChromeOptions()
	if runtime.GOOS == "windows" && store.get().SystemTitlebar {
		chromeFrameless, chromeTranslucent = false, false
		chromeBackdrop = application.Auto
	}
	bgType := application.BackgroundTypeSolid
	if chromeTranslucent {
		bgType = application.BackgroundTypeTranslucent
	}
	winW, winH := defaultWindowGeometry()
	// 复用上次的位置 / 尺寸（Windows 下校验仍在某块屏幕内），否则居中首启。
	initPos := application.WindowCentered
	initX, initY := 0, 0
	if x, y, w, h, ok := startupGeometry(store.get().Window); ok {
		initX, initY, winW, winH = x, y, w, h
		initPos = application.WindowXY
	}
	win := app.Window.NewWithOptions(application.WebviewWindowOptions{
		Title:                appName,
		Width:                winW,
		Height:               winH,
		X:                    initX,
		Y:                    initY,
		MinWidth:             defaultWinMinWidth,
		MinHeight:            defaultWinMinHeight,
		URL:                  "/",
		Frameless:            chromeFrameless,
		BackgroundType:       bgType,
		InitialPosition:      initPos,
		StartState:           application.WindowStateNormal,
		AllowSimpleEventEmit: true,
		EnableFileDrop:       true,
		BackgroundColour:     application.NewRGB(247, 248, 250),
		Windows: application.WindowsWindow{
			// 保留 frameless 的 Aero 阴影与 Win11 圆角；WebView2 原生命中测试支撑 app-region 自绘标题栏。
			DisableFramelessWindowDecorations: false,
			NonClientRegionSupport:            chromeFrameless,
			BackdropType:                      chromeBackdrop,
		},
	})
	api.window = win
	api.startMaximisedSync()
	api.trackWindowGeometry(win)
	app.Event.On("desktop:toggle-maximise", func(_ *application.CustomEvent) {
		win.ToggleMaximise()
	})
	app.Event.On("desktop:minimise", func(_ *application.CustomEvent) {
		win.Minimise()
	})
	app.Event.On("desktop:close", func(_ *application.CustomEvent) {
		api.hideToTray()
	})
	installDragOverlay := func(_ *application.WindowEvent) { api.scheduleDragOverlay() }
	win.OnWindowEvent(events.Mac.WebViewDidFinishNavigation, installDragOverlay)
	win.OnWindowEvent(events.Windows.WebViewNavigationCompleted, installDragOverlay)
	win.OnWindowEvent(events.Linux.WindowLoadFinished, installDragOverlay)
	settingsWin := app.Window.NewWithOptions(application.WebviewWindowOptions{
		Title:            appName + " Settings",
		Width:            settingsWindowWidth,
		Height:           settingsWindowOuterHeight(),
		URL:              "/?settings=1",
		Hidden:           true,
		Frameless:        true,
		AlwaysOnTop:      true,
		DisableResize:    true,
		BackgroundColour: application.NewRGB(255, 255, 255),
		Windows: application.WindowsWindow{
			HiddenOnTaskbar: true,
		},
	})
	api.settingsWindow = settingsWin
	app.Event.RegisterApplicationEventHook(events.Mac.ApplicationShouldHandleReopen, func(event *application.ApplicationEvent) {
		event.Cancel()
		restoreMainAfterDockClick(api.window, api.settingsWindow)
	})

	win.RegisterHook(events.Common.WindowClosing, func(e *application.WindowEvent) {
		api.mu.Lock()
		quit := api.quitting
		api.mu.Unlock()
		if quit {
			return
		}
		e.Cancel()
		// macOS 点关闭按系统习惯保留 Dock 图标（应用继续运行）；
		// Windows / Linux 由「关闭窗口时退出」偏好决定。
		if runtime.GOOS != "darwin" && api.store.get().CloseOnClose {
			api.requestQuit()
			return
		}
		api.hideToTray()
	})
	win.OnWindowEvent(events.Common.WindowMinimise, func(_ *application.WindowEvent) {
		if api.store.get().MinimizeToTray {
			api.hideToTray()
		}
	})
	settingsWin.RegisterHook(events.Common.WindowClosing, func(e *application.WindowEvent) {
		e.Cancel()
		settingsWin.Hide()
	})
	settingsWin.OnWindowEvent(events.Common.WindowLostFocus, func(_ *application.WindowEvent) {
		settingsWin.Hide()
	})

	setupTray(app, win, settingsWin, api, appName)

	if _, err := api.setAutostart(store.get().Autostart); err != nil {
		log.Printf("sync autostart: %v", err)
	}
	if err := api.sleep.set(store.get().PreventSleep); err != nil {
		log.Printf("enable sleep prevention: %v", err)
	}

	api.scheduleDragOverlay()
	go api.boot()

	if err := app.Run(); err != nil {
		log.Fatal(err)
	}
}
