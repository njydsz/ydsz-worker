//go:build !windows

package main

import "runtime"

// collectLoopbackDiagnostics 在非 Windows 平台只回显回环自连结果。
// netsh / WinINET 等系统侧证据是 Windows 特有的，避免产生误导性空段落。
func collectLoopbackDiagnostics(port int) string {
	probes := []string{
		probeLoopbackFamily("tcp4", "127.0.0.1:0"),
		probeLoopbackFamily("tcp6", "[::1]:0"),
	}
	if portLines := probeServicePort(port); portLines != "" {
		probes = append(probes, portLines)
	}
	return renderDiagnostics(probes, []diagSection{
		{Title: "平台", Body: runtime.GOOS + "/" + runtime.GOARCH},
	})
}
