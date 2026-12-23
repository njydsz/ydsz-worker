package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"sync"
)

type Locale string

const (
	LocaleZH Locale = "zh"
	LocaleEN Locale = "en"
)

// Settings is persisted at ~/.ydsz-worker/desktop-settings.json
type Settings struct {
	Locale         Locale `json:"locale"`
	Autostart      bool   `json:"autostart"`
	MinimizeToTray bool   `json:"minimizeToTray"`
	PreventSleep   bool   `json:"preventSleep"`
	// CloseOnClose: 点击关闭按钮时直接退出应用（默认 false = 隐藏到托盘继续运行）。
	CloseOnClose bool `json:"closeOnClose"`
	// SystemTitlebar: Windows 下使用系统原生标题栏而非自绘标题栏（重启生效）。
	SystemTitlebar bool `json:"systemTitlebar"`
	// Window 记忆主窗口位置与尺寸（仅窗口非最大化时记录； nil = 首次运行 / 无记忆）。
	Window *WindowGeometry `json:"window,omitempty"`
	Port   int             `json:"port,omitempty"`
}

// WindowGeometry 是主窗口的位置与尺寸（逻辑像素 / DIP），仅做本机记忆用。
type WindowGeometry struct {
	X      int `json:"x"`
	Y      int `json:"y"`
	Width  int `json:"width"`
	Height int `json:"height"`
}

func defaultSettings() Settings {
	return Settings{
		Locale:         LocaleEN,
		Autostart:      false,
		MinimizeToTray: true,
		PreventSleep:   false,
		CloseOnClose:   false,
		SystemTitlebar: false,
		Port:           8088,
	}
}

func ydszHome() string {
	if v := os.Getenv("YDSZ_HOME"); v != "" {
		return v
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return ".ydsz-worker"
	}
	return filepath.Join(home, ".ydsz-worker")
}

func portableDir() string {
	return filepath.Join(ydszHome(), "portable")
}

func settingsPath() string {
	return filepath.Join(ydszHome(), "desktop-settings.json")
}

type settingsStore struct {
	mu  sync.Mutex
	cur Settings
}

func loadSettings() Settings {
	s := defaultSettings()
	data, err := os.ReadFile(settingsPath())
	if err != nil {
		return s
	}
	_ = json.Unmarshal(data, &s)
	var legacy struct {
		PreventSleepMac bool `json:"preventSleepMac"`
	}
	_ = json.Unmarshal(data, &legacy)
	if !s.PreventSleep {
		s.PreventSleep = legacy.PreventSleepMac
	}
	if s.Port == 0 {
		s.Port = 8088
	}
	if s.Locale != LocaleZH {
		s.Locale = LocaleEN
	}
	return s
}

func (st *settingsStore) get() Settings {
	st.mu.Lock()
	defer st.mu.Unlock()
	return st.cur
}

func (st *settingsStore) save(next Settings) error {
	st.mu.Lock()
	defer st.mu.Unlock()
	if next.Port == 0 {
		next.Port = 8088
	}
	// 未提交的调用方（如只改外观项）不应抹掉已有窗口记忆。
	if next.Window == nil {
		next.Window = st.cur.Window
	}
	if err := os.MkdirAll(ydszHome(), 0o755); err != nil {
		return err
	}
	data, err := json.MarshalIndent(next, "", "  ")
	if err != nil {
		return err
	}
	if err := os.WriteFile(settingsPath(), data, 0o644); err != nil {
		return err
	}
	st.cur = next
	return nil
}

func localizedAppName(locale Locale) string {
	if locale == LocaleZH {
		return "云顶数字工作台"
	}
	return "Ydsz Worker"
}

func greenPlat() string {
	osName := runtime.GOOS
	arch := runtime.GOARCH
	switch osName {
	case "darwin":
		osName = "darwin"
	case "windows":
		osName = "windows"
	default:
		osName = "linux"
	}
	switch arch {
	case "arm64":
		arch = "arm64"
	default:
		arch = "amd64"
	}
	return osName + "-" + arch
}
