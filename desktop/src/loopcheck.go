package main

import (
	"context"
	"fmt"
	"net"
	"net/url"
	"os/exec"
	"strconv"
	"strings"
	"time"
)

// portFromURL 从目标站点 URL 提取端口；解析失败或无端口时返回 0（跳过端口探测）。
func portFromURL(raw string) int {
	u, err := url.Parse(strings.TrimSpace(raw))
	if err != nil {
		return 0
	}
	if u.Port() == "" {
		return 0
	}
	n, err := strconv.Atoi(u.Port())
	if err != nil || n <= 0 || n > 65535 {
		return 0
	}
	return n
}

// 回环连通性与本机环境诊断。目标：当内置服务已监听但窗口连不上 127.0.0.1 时，
// 区分「服务没起来」与「回环被安全软件 / 过滤驱动拦截」，把可定位的证据交给用户。
// 全部检查只读；任一命令不可用只记录原因，绝不阻塞启动。

const loopbackProbeTimeout = 3 * time.Second

// runCommand 执行只读外部命令并返回裁剪后的输出；命令缺失 / 超时只回错误。
func runCommand(name string, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 6*time.Second)
	defer cancel()
	out, err := exec.CommandContext(ctx, name, args...).CombinedOutput()
	return strings.TrimSpace(string(out)), err
}

// probeLoopbackFamily 在本机建立临时监听并自连一次，判断该协议栈回环是否可用。
// network 形如 "tcp4" / "tcp6"；返回一行结论文本。
func probeLoopbackFamily(network, addr string) string {
	label := "IPv4"
	if network == "tcp6" {
		label = "IPv6"
	}
	ln, err := net.Listen(network, addr)
	if err != nil {
		return fmt.Sprintf("[%s] 无法建立监听：%v", label, err)
	}
	defer ln.Close()
	endpoint := ln.Addr().String()
	conn, err := net.DialTimeout(network, endpoint, loopbackProbeTimeout)
	if err != nil {
		return fmt.Sprintf("[%s] 已在 %s 建立监听，但自连失败：%v", label, endpoint, err)
	}
	_ = conn.Close()
	return fmt.Sprintf("[%s] 已在 %s 建立监听，自连成功", label, endpoint)
}

// probeServicePort 测试本机服务的两个协议栈可达性，返回多行文本。
func probeServicePort(port int) string {
	if port <= 0 || port > 65535 {
		return ""
	}
	var lines []string
	for _, family := range []struct {
		label string
		addr  string
	}{
		{"IPv4", fmt.Sprintf("127.0.0.1:%d", port)},
		{"IPv6", fmt.Sprintf("[::1]:%d", port)},
	} {
		conn, err := net.DialTimeout("tcp", family.addr, loopbackProbeTimeout)
		if err != nil {
			lines = append(lines, fmt.Sprintf("服务端口 %s 不可连接：%v", family.addr, err))
			continue
		}
		_ = conn.Close()
		lines = append(lines, fmt.Sprintf("服务端口 %s 可连接", family.addr))
	}
	return strings.Join(lines, "\n")
}

// indentLines 给多行输出统一加两空格缩进，保持诊断块可读。
func indentLines(s string) string {
	s = strings.ReplaceAll(s, "\r\n", "\n")
	lines := strings.Split(s, "\n")
	for i, l := range lines {
		lines[i] = "  " + l
	}
	return strings.Join(lines, "\n")
}

// buildStartupReport 组装可导出的启动诊断报告（纯函数，便于测试断言）。
func buildStartupReport(target, message, logPath, dataDir, diag string) string {
	var b strings.Builder
	b.WriteString("云顶数字工作台 · 启动诊断报告\n")
	b.WriteString("生成时间：" + time.Now().Format("2006-01-02 15:04:05") + "\n")
	if target != "" {
		b.WriteString("目标站点：" + target + "\n")
	}
	b.WriteString("错误信息：" + orDash(message) + "\n")
	if logPath != "" {
		b.WriteString("日志文件：" + logPath + "\n")
	}
	if dataDir != "" {
		b.WriteString("数据目录：" + dataDir + "\n")
	}
	if diag != "" {
		b.WriteString("\n环境自检（用于定位是哪一层拦截）：\n")
		b.WriteString(diag)
		b.WriteString("\n")
	}
	b.WriteString("\n排查建议：\n")
	b.WriteString("  · 安全软件 / 防火墙：退出其「ARP 防火墙 / 局域网防护 / 联网控制」模块，或在入站规则中放行桌面客户端，然后重启。\n")
	b.WriteString("  · VPN / 加速器 / 系统代理：关闭后重启客户端（其驱动可能丢弃本机回环连接）。\n")
	b.WriteString("  · IPv4 失败、IPv6 成功：过滤只拦 IPv4，可尝试开启 IPv6 回退。\n")
	return b.String()
}

func orDash(v string) string {
	if strings.TrimSpace(v) == "" {
		return "—"
	}
	return v
}

// diagnosticsFileName 是导出到用户下载目录时的文件名。
func diagnosticsFileName() string {
	return "ydsz-worker-diagnostics-" + time.Now().Format("20060102-150405") + ".txt"
}
