import { Modal } from "antd";
import { useTranslation } from "react-i18next";
import { readDesktopSupport, isDesktopShell } from "../../utils/desktopChrome";
import { useDesktopChromeStyle } from "../../hooks/useDesktopChrome";
import { useUpdateStatus } from "../../hooks/useUpdateStatus";
import { useServerTimezone } from "../../hooks/useServerTimezone";
import { useTheme } from "../../context/ThemeContext";

interface AboutModalProps {
  open: boolean;
  onClose: () => void;
}

function row(label: string, value: string) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        gap: 16,
        padding: "7px 0",
        borderBottom: "1px solid var(--fn-border-secondary)",
        fontSize: 13,
      }}
    >
      <span style={{ color: "var(--fn-text-tertiary)", flexShrink: 0 }}>
        {label}
      </span>
      <span
        style={{
          color: "var(--fn-text-primary)",
          textAlign: "right",
          wordBreak: "break-all",
        }}
      >
        {value}
      </span>
    </div>
  );
}

/**
 * 关于弹窗：汇总产品版本、运行形态（桌面壳 / 浏览器）、本机环境（数据与日志
 * 目录，仅桌面壳注入时有值）、界面与服务信息。桌面壳侧数据由 Go 经
 * localStorage(`ydsz:support`) 注入，浏览器模式下留空。
 */
export default function AboutModal({ open, onClose }: AboutModalProps) {
  const { t, i18n } = useTranslation();
  const chromeStyle = useDesktopChromeStyle();
  const { isDark, palette } = useTheme();
  const support = readDesktopSupport();
  const { status } = useUpdateStatus();
  const timeZone = useServerTimezone();

  const inDesktop = isDesktopShell();
  const runMode = inDesktop
    ? t("about.runModeDesktop")
    : t("about.runModeBrowser");
  const shellLine = !inDesktop
    ? "—"
    : chromeStyle === "mac"
    ? t("about.chromeMac")
    : t("about.chromeWindows");

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      title={t("about.title")}
      width={480}
    >
      {row(
        t("about.version"),
        status?.current_version ? `v${status.current_version}` : "—",
      )}
      {row(t("about.runMode"), runMode)}
      {inDesktop ? row(t("about.shellChrome"), shellLine) : null}
      {inDesktop && support.dataDir
        ? row(t("about.dataDir"), support.dataDir)
        : null}
      {inDesktop && support.logPath
        ? row(t("about.logPath"), support.logPath)
        : null}
      {row(
        t("about.language"),
        i18n.language?.toLowerCase().startsWith("zh") ? "中文" : "English",
      )}
      {row(
        t("about.theme"),
        isDark ? t("about.themeDark") : t("about.themeLight"),
      )}
      {row(t("about.palette"), palette)}
      {row(t("about.timezone"), timeZone || "—")}
      {row(t("about.origin"), window.location.origin)}
    </Modal>
  );
}
