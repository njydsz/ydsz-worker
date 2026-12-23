package main

import (
	"strings"
	"testing"
)

func TestMaximisedStateJSSetsDatasetAndGlobalHook(t *testing.T) {
	on := maximisedStateJS(true)
	for _, needle := range []string{
		"document.documentElement",
		`setAttribute("data-maximized","true")`,
		"__YDSZ_DESKTOP_SET_MAXIMISED__(true)",
	} {
		if !strings.Contains(on, needle) {
			t.Fatalf("maximised JS missing %q: %s", needle, on)
		}
	}
	off := maximisedStateJS(false)
	if !strings.Contains(off, `setAttribute("data-maximized","false")`) ||
		!strings.Contains(off, "__YDSZ_DESKTOP_SET_MAXIMISED__(false)") {
		t.Fatalf("unmaximised JS should carry false state: %s", off)
	}
}
