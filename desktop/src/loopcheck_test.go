package main

import (
	"net"
	"runtime"
	"strings"
	"testing"
)

func goosArch() string { return runtime.GOOS + "/" + runtime.GOARCH }

func TestPortFromURL(t *testing.T) {
	cases := map[string]int{
		"http://127.0.0.1:8092/": 8092,
		"http://localhost:6317":  6317,
		"https://example.com":    0,
		"not a url":              0,
		"":                       0,
	}
	for raw, want := range cases {
		if got := portFromURL(raw); got != want {
			t.Fatalf("portFromURL(%q) = %d, want %d", raw, got, want)
		}
	}
}

func TestProbeServicePortReportsUnreachableWhenClosed(t *testing.T) {
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Skipf("cannot listen on loopback: %v", err)
	}
	port := ln.Addr().(*net.TCPAddr).Port
	lines := strings.Split(probeServicePort(port), "\n")
	if len(lines) == 0 || !strings.Contains(lines[0], "可连接") {
		t.Fatalf("open port should be connectable, got %q", lines)
	}
	_ = ln.Close()
	lines = strings.Split(probeServicePort(port), "\n")
	if len(lines) == 0 || !strings.Contains(lines[0], "不可连接") {
		t.Fatalf("closed port should fail, got %q", lines)
	}
}

func TestProbeServicePortSkipsInvalidPort(t *testing.T) {
	if got := probeServicePort(0); got != "" {
		t.Fatalf("invalid port should be skipped, got %q", got)
	}
}

func TestBuildStartupReportContainsKeySections(t *testing.T) {
	report := buildStartupReport(
		"http://127.0.0.1:8092/",
		"dial tcp: connectex timeout",
		"/home/user/.ydsz-worker/desktop-shell.log",
		"/home/user/.ydsz-worker",
		"回环连通性：\n  [IPv4] 自连成功",
	)
	for _, needle := range []string{
		"目标站点：http://127.0.0.1:8092/",
		"错误信息：dial tcp: connectex timeout",
		"日志文件：/home/user/.ydsz-worker/desktop-shell.log",
		"数据目录：/home/user/.ydsz-worker",
		"[IPv4] 自连成功",
		"排查建议",
	} {
		if !strings.Contains(report, needle) {
			t.Fatalf("report missing %q:\n%s", needle, report)
		}
	}
}

func TestRenderDiagnosticsGroupsAndIndents(t *testing.T) {
	out := renderDiagnostics([]string{"[IPv4] ok"}, []diagSection{
		{Title: "防火墙", Body: "Domain enabled=True"},
		{Title: "空段应跳过", Body: ""},
	})
	if !strings.Contains(out, "运行环境："+goosArch()) {
		t.Fatalf("missing runtime header: %s", out)
	}
	if !strings.Contains(out, "  [IPv4] ok") {
		t.Fatalf("probe should be indented: %s", out)
	}
	if !strings.Contains(out, "防火墙：\n  Domain enabled=True") {
		t.Fatalf("section should be titled and indented: %s", out)
	}
	if strings.Contains(out, "空段应跳过") {
		t.Fatal("empty section must be skipped")
	}
}
