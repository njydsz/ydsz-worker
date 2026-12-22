import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Button } from "antd";
import { useTranslation } from "react-i18next";
import {
  fetchPublicShare,
  type PublicShareView,
} from "../../api/modules/ydszThreads";
import { isNotFoundApiError } from "../../utils/apiError";
import { VoiceOutputProvider } from "../../context/VoiceOutputContext";
import { convertHistoryMessages } from "../Chat/hooks/useChat";
import { groupConsecutiveAssistantMessages } from "../Chat/utils/messageGrouping";
import AssistantTurnView from "../Chat/components/AssistantTurnView";
import MessageBubble from "../Chat/components/MessageBubble";
import type { MessageGroup } from "../Chat/utils/messageGrouping";
import styles from "./index.module.less";

type LoadState =
  | { kind: "loading" }
  | { kind: "missing" }
  | { kind: "error" }
  | { kind: "ready"; view: PublicShareView };

function turnLabel(
  group: MessageGroup,
  speakerNameByTimestamp: Map<number, string>,
): string {
  const first = group.messages[0];
  if (!first) return "";
  const stamped = speakerNameByTimestamp.get(first.timestamp);
  if (stamped) return stamped;
  return (
    group.messages
      .find((item) => item.speakerAgentId)
      ?.speakerAgentId?.trim() || ""
  );
}

export default function SharePage() {
  const { shareId = "" } = useParams();
  const { t } = useTranslation();
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  const load = useCallback(async () => {
    if (!shareId) {
      setState({ kind: "missing" });
      return;
    }
    setState({ kind: "loading" });
    try {
      const view = await fetchPublicShare(shareId);
      setState({ kind: "ready", view });
    } catch (error) {
      setState({ kind: isNotFoundApiError(error) ? "missing" : "error" });
    }
  }, [shareId]);

  useEffect(() => {
    void load();
  }, [load]);

  const title =
    state.kind === "ready"
      ? state.view.title || t("chat.sharePage.fallbackTitle")
      : t("chat.sharePage.fallbackTitle");

  useEffect(() => {
    const previous = document.title;
    document.title = title;
    return () => {
      document.title = previous;
    };
  }, [title]);

  const groups = useMemo(() => {
    if (state.kind !== "ready") {
      return { groups: [], speakerNameByTimestamp: new Map<number, string>() };
    }
    const speakerNameByTimestamp = new Map<number, string>();
    for (const message of state.view.messages) {
      if (!message.timestamp) continue;
      const name =
        message.role === "user"
          ? message.author_name || t("chat.sharePage.user")
          : message.speaker_name || state.view.agent_name;
      speakerNameByTimestamp.set(message.timestamp, name);
    }
    const converted = convertHistoryMessages(
      state.view.messages.map((message) => ({
        role: message.role,
        content: message.content,
        timestamp: message.timestamp,
        decision: message.decision,
      })),
    );
    return {
      groups: groupConsecutiveAssistantMessages(converted),
      speakerNameByTimestamp,
    };
  }, [state, t]);

  return (
    <div className={styles.shell}>
      <div className={styles.column}>
        <header className={styles.header}>
          <div>
            <h1 className={styles.title}>{title}</h1>
            {state.kind === "ready" && state.view.agent_name ? (
              <p className={styles.agent}>{state.view.agent_name}</p>
            ) : null}
          </div>
          <span className={styles.badge}>{t("chat.sharePage.readonly")}</span>
        </header>

        {state.kind === "loading" ? (
          <p className={styles.state}>{t("common.loading", "加载中…")}</p>
        ) : null}

        {state.kind === "missing" ? (
          <p className={styles.state}>{t("chat.sharePage.notFound")}</p>
        ) : null}

        {state.kind === "error" ? (
          <div className={styles.state}>
            <p>{t("chat.sharePage.loadFailed")}</p>
            <Button onClick={() => void load()}>{t("common.retry")}</Button>
          </div>
        ) : null}

        {state.kind === "ready" ? (
          <VoiceOutputProvider>
            {!state.view.ready ? (
              <p className={styles.note}>{t("chat.sharePage.preparing")}</p>
            ) : null}
            {state.view.truncated ? (
              <p className={styles.note}>{t("chat.sharePage.truncated")}</p>
            ) : null}
            {groups.groups.length === 0 ? (
              state.view.ready ? (
                <p className={styles.state}>{t("chat.sharePage.empty")}</p>
              ) : null
            ) : (
              <div className={styles.transcript}>
                {groups.groups.map((group) => {
                  const first = group.messages[0];
                  if (!first) return null;
                  const assistant =
                    group.isGroup ||
                    first.role === "assistant" ||
                    first.role === "tool";
                  const label = turnLabel(group, groups.speakerNameByTimestamp);
                  return (
                    <section key={first.id} className={styles.turn}>
                      {label ? (
                        <div
                          className={
                            first.role === "user"
                              ? `${styles.speaker} ${styles.speakerUser}`
                              : styles.speaker
                          }
                        >
                          {label}
                        </div>
                      ) : null}
                      {assistant ? (
                        <AssistantTurnView messages={group.messages} />
                      ) : (
                        <MessageBubble message={first} />
                      )}
                    </section>
                  );
                })}
              </div>
            )}
            <p className={styles.footer}>{t("chat.sharePage.footer")}</p>
            <div className={styles.state}>
              <Button onClick={() => void load()}>
                {t("chat.sharePage.refresh")}
              </Button>
            </div>
          </VoiceOutputProvider>
        ) : null}
      </div>
    </div>
  );
}
