# Ydsz Worker 桌面客户端（Wails v3 + 绿色便携运行时）

桌面客户端的全部代码都位于本目录。注意：这里**不是** `src/ydsz/infra/desktop`（那个目录是远程桌面画面推流能力）。

| 路径 | 职责 |
|------|------|
| [`portable/`](portable/) | 绿色免安装 zip 打包（原 `scripts/green/`） |
| [`src/`](src/) | Wails v3 外壳：加载内置 zip、启动 Ydsz Worker、托盘与设置 |
| [`package-release.sh`](package-release.sh) | 本机端到端「便携运行时 + Wails」发布构建脚本 |

## 数据目录

与 Ydsz Worker CLI / 服务端默认保持一致：

- `YDSZ_HOME`：默认为 `~/.ydsz-worker`（若已设置环境变量 `YDSZ_HOME` 则使用其值）
- 绿色运行时解压目录：`~/.ydsz-worker/portable/`
- 桌面壳设置文件：`~/.ydsz-worker/desktop-settings.json`

## 构建绿色 zip

在仓库根目录执行：

```bash
make -f desktop/portable/Makefile green
```

CI（`.github/workflows/ydsz-desktop.yml`）按各平台原生架构分别构建。`v*` 标签以及 `workflow_dispatch`（`platforms=all`）会构建全部 6 个变体；涉及 `desktop/` 改动的 Pull Request 会构建 `darwin-*` 与 `windows-*`（amd64 + arm64）。每个任务都先生成绿色 zip，再打包对应的 Wails 应用。

## 构建完整桌面安装包

在对应平台的原生机器上运行端到端脚本。脚本会构建 Dashboard、生成并校验便携运行时、将其嵌入 Wails，并产出最终原生安装包：

```bash
desktop/package-release.sh
# 复用已有的便携包（例如 desktop/portable/release/ydsz-worker-portable-<plat>-<version>.zip）：
desktop/package-release.sh darwin-arm64 --reuse-portable
```

Wails 需要原生环境打包，因此全部 6 个变体由 CI 矩阵在 macOS、Linux、Windows runner 上分别构建，而不是在本地交叉编译。Windows 打包还需要 [NSIS](https://nsis.sourceforge.io/)（`makensis`），以产出 `.exe` 安装程序而不是便携单文件二进制。

## 单独构建 Wails 外壳

在 **`desktop/src`** 目录下执行（该目录包含 `Taskfile.yml` 和 `build/config.yml`）。依赖 **Go 1.25+** 和 [Wails v3](https://v3.wails.io/) `v3.0.0-beta.13`：

```bash
go install github.com/wailsapp/wails/v3/cmd/wails3@v3.0.0-beta.13
cd desktop/src
go mod tidy
wails3 build            # 开发二进制输出到 desktop/src/bin/
wails3 task package ARCH=arm64 VERSION=<version> \
  PORTABLE_ZIP=../portable/release/ydsz-worker-portable-darwin-arm64-<version>.zip
```

连接一个已经在运行的 Ydsz Worker 进行联调（跳过内置绿色 zip）：

```bash
cd desktop/src
YDSZ_DESKTOP_URL=http://127.0.0.1:8088 wails3 dev
```

未设置 `YDSZ_DESKTOP_URL` 时，首次启动会优先使用有效的 `~/.ydsz-worker/portable/`，否则解压桌面安装包内附带的 zip（Windows 和 Linux 内嵌在二进制中，macOS 位于 `Contents/Resources`）。桌面壳**不会联网下载 Ydsz**。本地调试运行时可设置 `YDSZ_DESKTOP_PORTABLE_ZIP=/absolute/path/ydsz-worker-portable-<plat>-<version>.zip`。

后续启动时，若安装包附带的便携版本更新，桌面壳会先在 `~/.ydsz-worker/backups/` 下创建一致性 SQLite 备份，再替换已解压的运行时。升级后的 Ydsz Worker 进程在启动时正常执行数据库迁移。已解压的较新版本运行时不会被降级；PostgreSQL 由外部管理，桌面壳不会复制其数据。

GitHub Release 产物命名遵循 `ydsz-worker-<kind>-<os>-<arch>-<version>.<ext>`：

- 桌面 GUI 安装包：`ydsz-worker-desktop-<plat>-<version>.dmg`（macOS，打开后将 `Ydsz.app` 拖入 Applications）、`.exe`（Windows NSIS 安装程序，安装到 `Program Files\Ydsz Worker` 并创建开始菜单与桌面快捷方式）、`.tar.gz`（Linux）
- 绿色运行时 zip：`ydsz-worker-portable-<plat>-<version>.zip`
- PyPI wheel 仍为 `ydsz-worker-<version>-py3-none-any.whl`（遵循 PEP 427）

Linux 的 tar.gz 只包含 GUI 二进制，没有单独的便携 zip 或服务端终端进程。运行时升级仍由 Ydsz Worker 负责：桌面壳设置 `YDSZ_GREEN_PACKAGES`，使 `ydsz-worker update` 通过现有的 `--target` 逻辑升级解压后的 `packages/` 目录。

Linux 链接还需要 GTK4 + WebKitGTK 6；macOS 要求 12+。

## 图标规范

| 文件 | 用途 | 规范 |
|------|------|------|
| `src/build/appicon.png` | Windows `.ico`、Linux 图标 | 满幅 512x512 图稿 |
| `src/build/appicon-macos.png` | macOS `.icns` | 1024x1024 画布，图稿为居中的 824x824 |
| `src/assets/tray-icon.png` | 托盘图标 + Windows/Linux 应用图标 | 满幅 |
| `src/assets/tray-icon-template.png` | macOS 菜单栏图标 | 88px 画布，64px 透明底黑色图形 |

macOS 会把 Dock 与菜单栏两个位置缩放到固定尺寸框，因此留白必须直接画在图稿里：Dock 遵循 Apple 的 824/1024 图标网格；Wails 会把菜单栏图片缩放到整个 `NSStatusBar` 厚度（22pt），其中图形本身应保持约 16pt。任一位置若使用满幅无留白图稿，渲染出来都会比其他应用图标大一圈。macOS 的 Dock 图标只来自应用包内的 `icons.icns`（相关逻辑见 `src/icons_darwin.go` 中的 `applyAppIcon`）。
