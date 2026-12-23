//go:build windows

package main

import (
	"os"
	"runtime"
	"strings"
)

// diagSection 是一条诊断分组：标题 + 已缩进 / 已格式化的正文。
type diagSection struct {
	Title string
	Body  string
}

// renderDiagnostics 把探测行与分组拼成整份报告（纯函数，便于测试）。
func renderDiagnostics(probes []string, sections []diagSection) string {
	var b strings.Builder
	b.WriteString("运行环境：" + runtime.GOOS + "/" + runtime.GOARCH)
	if len(probes) > 0 {
		b.WriteString("\n回环连通性：\n")
		b.WriteString(indentLines(strings.Join(probes, "\n")))
	}
	for _, s := range sections {
		if s.Body == "" {
			continue
		}
		b.WriteString("\n" + s.Title + "：\n")
		b.WriteString(indentLines(s.Body))
	}
	return strings.TrimRight(b.String(), "\n") + "\n"
}

// collectLoopbackDiagnostics 在启动失败时采集本机环境证据（只读）：
// 回环自连、服务端口可达性、动态端口排除区间、防火墙配置、安全防护进程、
// 系统代理与过滤驱动列表。用于区分「服务未起来」与「回环被拦截」。
func collectLoopbackDiagnostics(port int) string {
	probes := []string{
		probeLoopbackFamily("tcp4", "127.0.0.1:0"),
		probeLoopbackFamily("tcp6", "[::1]:0"),
	}
	if portLines := probeServicePort(port); portLines != "" {
		probes = append(probes, strings.Split(portLines, "\n")...)
	}

	ps := func(script string) string {
		out, err := runCommand("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)
		if out == "" {
			if err != nil {
				return "(不可用: " + err.Error() + ")"
			}
			return "(无输出)"
		}
		return out
	}
	netsh := func(args ...string) string {
		out, err := runCommand("netsh.exe", args...)
		if out == "" {
			if err != nil {
				return "(不可用: " + err.Error() + ")"
			}
			return "(无输出)"
		}
		return out
	}

	proxyParts := []string{}
	for _, k := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"} {
		if v := os.Getenv(k); v != "" {
			proxyParts = append(proxyParts, k+"="+v)
		} else if v := os.Getenv(strings.ToLower(k)); v != "" {
			proxyParts = append(proxyParts, strings.ToLower(k)+"="+v)
		}
	}
	if len(proxyParts) == 0 {
		proxyParts = append(proxyParts, "(未设置)")
	}

	sections := []diagSection{
		{Title: "系统版本", Body: ps(`(Get-CimInstance Win32_OperatingSystem).Caption + " build " + [System.Environment]::OSVersion.Version.Build`)},
		{Title: "IPv4 动态端口排除区间", Body: netsh("interface", "ipv4", "show", "excludedportrange", "protocol=tcp")},
		{Title: "IPv6 动态端口排除区间", Body: netsh("interface", "ipv6", "show", "excludedportrange", "protocol=tcp")},
		{Title: "防火墙配置文件状态", Body: ps(`Get-NetFirewallProfile | ForEach-Object { $_.Name + " enabled=" + $_.Enabled }`)},
		{Title: "疑似安全防护 / 代理相关进程", Body: ps(`Get-Process | Where-Object { $_.ProcessName -match '360|huorong|hsdiag|QQPCMgr|QQPCRTP|Tencent|Defender|MsMpEng|SgrmBroker|NisSrv|SafeDog|HipsMain|HipsTray|hipstray|usysdiag|sysdiag' } | Select-Object -ExpandProperty ProcessName -Unique`)},
		{Title: "环境变量代理", Body: strings.Join(proxyParts, " ")},
		{Title: "系统代理（WinINET）", Body: ps(`$k='HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'; $p=Get-ItemProperty -Path $k; "ProxyEnable=" + $p.ProxyEnable + " ProxyServer=" + $p.ProxyServer + " AutoConfigURL=" + $p.AutoConfigURL`)},
	}
	// fltmc 需要管理员权限，缺失或失败时只给说明。
	if out, err := runCommand("fltmc.exe", "filters"); err == nil && out != "" {
		sections = append(sections, diagSection{Title: "过滤驱动（WFP，需管理员）", Body: out})
	}
	return renderDiagnostics(probes, sections)
}
