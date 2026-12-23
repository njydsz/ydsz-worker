import { useEffect, useState } from "react";
import type { DesktopChromeStyle } from "../../utils/desktopChrome";
import {
  DESKTOP_MAXIMISED_EVENT,
  emitDesktopWindowAction,
} from "../../utils/desktopChrome";
import { Minus, Square, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./DesktopWindowControls.module.less";

interface DesktopWindowControlsProps {
  chrome: DesktopChromeStyle;
}

function readInitialMaximised(): boolean {
  return document.documentElement.getAttribute("data-maximized") === "true";
}

export default function DesktopWindowControls({
  chrome,
}: DesktopWindowControlsProps) {
  const { t } = useTranslation();
  const [maximised, setMaximised] = useState(readInitialMaximised);

  // 真实窗口状态由桌面壳轮询后注入（Wails 无最大化事件）。
  useEffect(() => {
    if (chrome !== "windows") return;
    const onChange = (event: Event) =>
      setMaximised((event as CustomEvent<boolean>).detail);
    window.addEventListener(DESKTOP_MAXIMISED_EVENT, onChange);
    return () => window.removeEventListener(DESKTOP_MAXIMISED_EVENT, onChange);
  }, [chrome]);
  const minimise = t("desktopChrome.minimize", "Minimize");
  const maximise = t("desktopChrome.maximize", "Maximize");
  const close = t("desktopChrome.close", "Close");

  if (chrome === "mac") {
    return (
      <div
        className={styles.mac}
        data-ydsz-no-drag="true"
        aria-label={t("desktopChrome.group", "Window controls")}
      >
        <button
          type="button"
          className={`${styles.light} ${styles.zoom}`}
          aria-label={maximise}
          onClick={() => emitDesktopWindowAction("toggle-maximise")}
        >
          <span className={styles.glyph} aria-hidden>
            +
          </span>
        </button>
        <button
          type="button"
          className={`${styles.light} ${styles.min}`}
          aria-label={minimise}
          onClick={() => emitDesktopWindowAction("minimise")}
        >
          <span className={styles.glyph} aria-hidden>
            –
          </span>
        </button>
        <button
          type="button"
          className={`${styles.light} ${styles.close}`}
          aria-label={close}
          onClick={() => emitDesktopWindowAction("close")}
        >
          <span className={styles.glyph} aria-hidden>
            ×
          </span>
        </button>
      </div>
    );
  }

  return (
    <div
      className={styles.windows}
      data-ydsz-no-drag="true"
      aria-label={t("desktopChrome.group", "Window controls")}
    >
      <button
        type="button"
        className={styles.winBtn}
        aria-label={minimise}
        onClick={() => emitDesktopWindowAction("minimise")}
      >
        <Minus size={12} strokeWidth={2} aria-hidden />
      </button>
      <button
        type="button"
        className={styles.winBtn}
        aria-label={
          maximised ? t("desktopChrome.restore", "Restore") : maximise
        }
        title={maximised ? t("desktopChrome.restore", "Restore") : maximise}
        onClick={() => emitDesktopWindowAction("toggle-maximise")}
      >
        {maximised ? (
          <svg
            width="12"
            height="12"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <rect x="8" y="8" width="12" height="12" rx="1.5" />
            <path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" />
          </svg>
        ) : (
          <Square size={10} strokeWidth={2} aria-hidden />
        )}
      </button>
      <button
        type="button"
        className={`${styles.winBtn} ${styles.winClose}`}
        aria-label={close}
        onClick={() => emitDesktopWindowAction("close")}
      >
        <X size={12} strokeWidth={2} aria-hidden />
      </button>
    </div>
  );
}
