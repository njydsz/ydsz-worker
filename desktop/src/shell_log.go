package main

import (
	"io"
	"log"
	"os"
	"path/filepath"
)

// shellLogPath 是桌面壳日志落盘位置（本机数据目录下）。
// Windows GUI 子系统（-H windowsgui）的安装版没有控制台，stdout 句柄无效，
// 不落盘时启动失败将无迹可查；诊断面板会把该路径展示给用户。
func shellLogPath() string {
	return filepath.Join(ydszHome(), "desktop-shell.log")
}

// stdoutTolerant 吞掉 os.Stdout 的写入错误：GUI 子系统的 stdout 句柄可能无效，
// io.MultiWriter 一旦某个 Writer 返回错误就会整体放弃，紧邻其后的日志文件
// Writer 会因此永远收不到内容。
type stdoutTolerant struct{}

func (stdoutTolerant) Write(p []byte) (int, error) {
	_, _ = os.Stdout.Write(p)
	return len(p), nil
}

// setupShellLog 把壳日志落到本机数据目录，同时保留 stdout 以便开发期观察。
func setupShellLog() *os.File {
	path := shellLogPath()
	if path == "" {
		return nil
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o600)
	if err != nil {
		log.Printf("打开壳日志失败（不影响运行）: %v", err)
		return nil
	}
	log.SetOutput(io.MultiWriter(stdoutTolerant{}, f))
	return f
}
