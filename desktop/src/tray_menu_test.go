package main

import "testing"

func TestTrayMenuConfigPerPlatform(t *testing.T) {
	cases := []struct {
		goos               string
		wantCloseOnClose   bool
		wantSystemTitlebar bool
	}{
		{"windows", true, true},
		{"linux", true, false},
		{"darwin", false, false},
	}
	for _, c := range cases {
		got := trayMenuConfigFor(c.goos)
		if got.ShowCloseOnClose != c.wantCloseOnClose {
			t.Fatalf("%s ShowCloseOnClose = %v, want %v", c.goos, got.ShowCloseOnClose, c.wantCloseOnClose)
		}
		if got.ShowSystemTitlebar != c.wantSystemTitlebar {
			t.Fatalf("%s ShowSystemTitlebar = %v, want %v", c.goos, got.ShowSystemTitlebar, c.wantSystemTitlebar)
		}
	}
}

func TestTrayMenuLabelsAreNonEmpty(t *testing.T) {
	for _, label := range []string{
		trayOpen, trayPreferences, trayAutostart, trayMinimize,
		traySleep, trayCloseQuit, trayTitlebar, trayQuit,
	} {
		if label == "" {
			t.Fatal("tray menu label must not be empty")
		}
	}
}
