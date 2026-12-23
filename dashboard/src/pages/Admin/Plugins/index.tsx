import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Tabs } from "antd";
import { Boxes, Palette, Puzzle, Store, Wrench } from "lucide-react";
import PageShell from "../../../layouts/PageShell";
import { useSettingsHeader } from "../../../layouts/SettingsWindow/SettingsHeaderContext";
import TabLabel from "../../../components/TabLabel";
import { InstalledPluginsPanel } from "./InstalledPluginsPanel";
import { CustomPluginsPanel } from "./CustomPluginsPanel";
import { BuiltinPluginsPanel } from "./BuiltinPluginsPanel";
import { PluginMarketPanel } from "./PluginMarketPanel";
import ThemesPanel from "./ThemesPanel";
import { useCurrentUser } from "../../../hooks/useCurrentUser";
import { PLUGIN_TAB_PERMISSIONS, userCan } from "../../../utils/permissions";

type TabKey = "installed" | "custom" | "builtin" | "themes" | "market";

function parseTab(raw: string | null): TabKey {
  if (
    raw === "custom" ||
    raw === "builtin" ||
    raw === "themes" ||
    raw === "market"
  ) {
    return raw;
  }
  // Legacy ?tab=agent-tools redirects to installed (tools live in plugin detail).
  return "installed";
}

export default function AdminPluginsPage() {
  const { t } = useTranslation();
  const user = useCurrentUser();
  const inSettings = useSettingsHeader(
    {
      title: t("pageShell.adminPlugins.title"),
      subtitle: t("pageShell.adminPlugins.subtitle"),
    },
    [],
  );
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState<TabKey>(() =>
    parseTab(searchParams.get("tab")),
  );

  useEffect(() => {
    setActiveTab(parseTab(searchParams.get("tab")));
  }, [searchParams]);

  const selectTab = (key: string) => {
    const next = parseTab(key);
    setActiveTab(next);
    if (next === "installed") {
      searchParams.delete("tab");
      setSearchParams(searchParams, { replace: true });
    } else {
      setSearchParams({ tab: next }, { replace: true });
    }
  };

  return (
    <PageShell.FillTabs
      title={t("pageShell.adminPlugins.title")}
      subtitle={t("pageShell.adminPlugins.subtitle")}
      hideTitle={inSettings}
    >
      <Tabs
        activeKey={activeTab}
        onChange={selectTab}
        items={[
          {
            key: "installed",
            label: (
              <TabLabel icon={Puzzle}>{t("plugins.tabInstalled")}</TabLabel>
            ),
            children: <InstalledPluginsPanel />,
          },
          {
            key: "custom",
            label: <TabLabel icon={Wrench}>{t("plugins.tabCustom")}</TabLabel>,
            children: <CustomPluginsPanel />,
          },
          {
            key: "builtin",
            label: <TabLabel icon={Boxes}>{t("plugins.tabBuiltin")}</TabLabel>,
            children: <BuiltinPluginsPanel />,
          },
          ...(userCan(user, PLUGIN_TAB_PERMISSIONS.themes)
            ? [
                {
                  key: "themes",
                  label: (
                    <TabLabel icon={Palette}>{t("plugins.tabThemes")}</TabLabel>
                  ),
                  children: <ThemesPanel />,
                },
              ]
            : []),
          {
            key: "market",
            label: <TabLabel icon={Store}>{t("plugins.tabMarket")}</TabLabel>,
            children: <PluginMarketPanel />,
          },
        ]}
      />
    </PageShell.FillTabs>
  );
}
