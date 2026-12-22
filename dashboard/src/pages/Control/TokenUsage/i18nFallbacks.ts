/**
 * Fallback copy for Token Usage Studio strings.
 *
 * The dashboard locale bundles deliberately stay untouched during this port;
 * every ``tokenUsage.studio.*`` key resolved through `useUsageT` falls back to
 * the bilingual copy below until the locale JSON catches up. Keys that already
 * exist in `locales/*.json` win over these defaults.
 */

import { useCallback } from "react";
import { useTranslation } from "react-i18next";

type Copy = { zh: string; en: string };

const FALLBACKS: Record<string, Copy> = {
  allModels: { zh: "全部模型", en: "All models" },
  "anatomy.cacheRead": { zh: "缓存读取", en: "Cache read" },
  "anatomy.cacheWrite": { zh: "缓存写入", en: "Cache write" },
  "anatomy.inputOutputRatio": {
    zh: "输入 {{input}} · 输出 {{output}}",
    en: "In {{input}} · Out {{output}}",
  },
  "anatomy.reasoning": { zh: "思考推理", en: "Reasoning" },
  "anatomy.regularOutput": { zh: "常规输出", en: "Regular output" },
  "anatomy.subtitle": {
    zh: "缓存读取、未命中输入、缓存写入、常规输出与思考推理五段占比",
    en: "Five-part breakdown of cache read, uncached input, cache write, regular output, and reasoning",
  },
  "anatomy.title": { zh: "Token 构成解剖", en: "Token Anatomy" },
  "anatomy.uncachedInput": { zh: "未命中输入", en: "Uncached input" },
  avgCallsPerRow: {
    zh: "均值 {{avg}} 次模型调用 / 记录",
    en: "Avg {{avg}} model calls / record",
  },
  "calendar.activeDays": { zh: "活跃天数", en: "Active days" },
  "calendar.currentStreak": { zh: "当前连续活跃", en: "Current streak" },
  "calendar.daysUnit": { zh: "{{count}} 天", en: "{{count}}d" },
  "calendar.less": { zh: "少", en: "Less" },
  "calendar.lifetimeTotal": { zh: "历史累计总用量", en: "Lifetime total" },
  "calendar.longestStreak": { zh: "最长连续活跃", en: "Longest streak" },
  "calendar.modeCumulative": { zh: "累计", en: "Cumulative" },
  "calendar.modeDots": { zh: "圆点", en: "Dots" },
  "calendar.modeTiles": { zh: "色块", en: "Tiles" },
  "calendar.more": { zh: "多", en: "More" },
  "calendar.peakDay": { zh: "单日峰值", en: "Peak day" },
  "calendar.subtitle": {
    zh: "活跃 {{active}} / {{total}} 天",
    en: "{{active}} / {{total}} active days",
  },
  "calendar.title": {
    zh: "近 52 周活跃热力日历",
    en: "52-Week Activity Calendar",
  },
  "context.avgGrowth": { zh: "单轮平均增量", en: "Avg growth / turn" },
  "context.comp.conversation": { zh: "对话上下文", en: "Conversation" },
  "context.comp.memory": { zh: "记忆召回", en: "Memory" },
  "context.comp.system": { zh: "系统提示", en: "System" },
  "context.comp.tool_results": { zh: "工具结果", en: "Tool results" },
  "context.comp.tools": { zh: "工具定义", en: "Tools" },
  "context.compactionCount": {
    zh: "{{count}} 次压缩",
    en: "{{count}} compactions",
  },
  "context.expertsSub": {
    zh: "综合缓存命中 (35)、首轮轻量化 (25)、单轮增速 (20) 与窗口余量 (20) 四项维度",
    en: "Composite score across cache efficiency (35), lean start (25), turn growth (20), and headroom (20)",
  },
  "context.expertsTitle": {
    zh: "专家上下文健康评分",
    en: "Expert Context Health",
  },
  "context.insightHeavyStart": {
    zh: "首轮输入偏高（{{start}} / {{window}} 窗口），建议精简系统提示词、工具清单或记忆注入体积。",
    en: "has a heavy initial prompt ({{start}} / {{window}} window). Consider trimming system prompts, tools, or injected memory.",
  },
  "context.insightLowCache": {
    zh: "缓存命中率偏低（{{hit}}%，健康分 {{score}}），建议检查动态前缀是否导致 prompt cache 频繁失效。",
    en: "has low cache hit rate ({{hit}}%, score {{score}}). Check if dynamic prompt prefixes break prompt caching.",
  },
  "context.peakInput": { zh: "峰值单轮输入", en: "Peak input" },
  "context.peakLabel": { zh: "峰值水位", en: "Peak" },
  "context.startInput": { zh: "首轮起手输入", en: "First-turn input" },
  "context.sub.cache": { zh: "缓存效率", en: "Cache" },
  "context.sub.growth": { zh: "增长控制", en: "Growth" },
  "context.sub.headroom": { zh: "窗口余量", en: "Headroom" },
  "context.sub.lean_start": { zh: "轻量化起手", en: "Lean start" },
  "context.tag.cache_friendly": { zh: "缓存友好", en: "Cache friendly" },
  "context.tag.cache_low": { zh: "缓存偏低", en: "Low cache" },
  "context.tag.compacted": {
    zh: "已触发 {{value}} 次压缩",
    en: "Compacted {{value}}×",
  },
  "context.tag.heavy_start": { zh: "首轮偏重", en: "Heavy start" },
  "context.tag.lean_start": { zh: "轻装起手", en: "Lean start" },
  "context.typicalInput": { zh: "典型单轮输入", en: "Typical input" },
  "context.watermarksSub": {
    zh: "展示近期高水位会话的输入占比走势（80% 预警线与绿色压缩回落点）",
    en: "Input saturation trajectory for high-watermark sessions (80% warning line & green compaction drops)",
  },
  "context.watermarksTitle": {
    zh: "会话上下文水位与压缩曲线",
    en: "Session Context Watermarks & Compaction",
  },
  "context.windowLimit": { zh: "上下文窗口", en: "Context window" },
  deletedBadge: { zh: "已删除", en: "Deleted" },
  disclaimer: {
    zh: "数据来自 Ydsz Worker 用量账本与 Trajectory 轨迹日志；删除专家或用户后仍保留历史快照。",
    en: "Figures combine Ydsz Worker usage ledger and trajectory logs; deleted experts and users retain snapshot history.",
  },
  exportTruncatedNotice: {
    zh: "明细已达导出上限，仅导出最近 {{exported}} / {{total}} 条记录；请缩小时间区间以获取完整明细。",
    en: "Export capped at the latest {{exported}} of {{total}} rows. Narrow the date range for complete detail.",
  },
  "health.excellent": { zh: "高效命中", en: "High hit" },
  "health.normal": { zh: "正常", en: "Normal" },
  "ledger.colSource": { zh: "来源", en: "Source" },
  "ledger.colTime": { zh: "时间", en: "Time" },
  "ledger.colUser": { zh: "用户", en: "User" },
  "ledger.searchPlaceholder": {
    zh: "搜索专家 / 模型 / 来源 / 会话 ID...",
    en: "Search expert / model / source / thread ID...",
  },
  "ledger.subtitle": {
    zh: "按时间倒序分页展示，共 {{total}} 条记录",
    en: "Newest first · {{total}} records total",
  },
  "ledger.title": { zh: "请求账本明细", en: "Request Ledger" },
  "metric.cacheRead": { zh: "缓存命中", en: "Cache read" },
  "metric.calls": { zh: "调用数", en: "Calls" },
  "metric.reasoning": { zh: "思考推理", en: "Reasoning" },
  "metric.tokens": { zh: "Tokens", en: "Tokens" },
  otherItems: { zh: "其他 ({{count}} 项)", en: "Other ({{count}})" },
  "overview.channelMix": { zh: "通道分布", en: "Channels" },
  "overview.insightActiveScope": {
    zh: "{{experts}} 位专家 · {{models}} 个模型",
    en: "{{experts}} experts · {{models}} models",
  },
  "overview.insightAutoDetail": {
    zh: "团队 {{team}}% · 定时 {{cron}}% · 后台 {{bg}}%",
    en: "Team {{team}}% · Cron {{cron}}% · BG {{bg}}%",
  },
  "overview.insightAutoShare": { zh: "非主对话占比", en: "Non-chat share" },
  "overview.insightCache": { zh: "缓存命中率", en: "Cache hit rate" },
  "overview.insightReasoning": {
    zh: "思考推理占输出比",
    en: "Reasoning / output",
  },
  "overview.insightTools": { zh: "工具调用次数", en: "Tool calls" },
  "overview.insightsSub": {
    zh: "缓存效率、思考推理、工具调用与自动化占比快照",
    en: "Snapshot of cache efficiency, reasoning share, tool volume, and automation mix",
  },
  "overview.insightsTitle": { zh: "结构化用量洞察", en: "Usage Insights" },
  "overview.topModelsSub": {
    zh: "按 Token 消耗排序，长尾自动折叠以保证 100% 守恒",
    en: "Ranked by token volume with tail folded for 100% conservation",
  },
  "overview.topModelsTitle": { zh: "主要模型分布", en: "Top Models" },
  pageSubtitle: {
    zh: "覆盖主对话、团队协作、定时任务与后台记忆/关怀调用的全口径账本与上下文健康分析",
    en: "Full-scope ledger across chat, teams, cron, and background memory/care calls with context health diagnostics",
  },
  recordsCount: { zh: "{{count}} 条记录", en: "{{count}} records" },
  "sessions.activeFootprint": {
    zh: "活跃专家 / 通道",
    en: "Experts / Channels",
  },
  "sessions.avgLatency": { zh: "平均耗时", en: "Avg latency" },
  "sessions.chatTeamMix": {
    zh: "主对话 {{chat}} · 团队 {{team}}",
    en: "Chat {{chat}} · Team {{team}}",
  },
  "sessions.deletedSession": { zh: "已删除会话", en: "Deleted session" },
  "sessions.distSub": {
    zh: "按专家或通道查看会话级 Token 占比",
    en: "Session token share by expert or channel",
  },
  "sessions.distTitle": { zh: "会话消耗分布", en: "Session Distribution" },
  "sessions.lastActive": { zh: "最近活跃", en: "Last active" },
  "sessions.medianP90": {
    zh: "中位 {{median}} · P90 {{p90}}",
    en: "Median {{median}} · P90 {{p90}}",
  },
  "sessions.noToolData": {
    zh: "当前区间暂无工具调用轨迹记录",
    en: "No tool trajectory records in this range",
  },
  "sessions.recentSub": {
    zh: "共匹配 {{total}} 条会话",
    en: "{{total}} matching sessions",
  },
  "sessions.recentTitle": { zh: "近期会话明细", en: "Recent Sessions" },
  "sessions.searchPlaceholder": {
    zh: "搜索会话标题 / 专家 / 模型 / 通道...",
    en: "Search title / expert / model / channel...",
  },
  "sessions.sessionTokens": { zh: "会话总 Token", en: "Session tokens" },
  "sessions.sortTokens": { zh: "Token", en: "Tokens" },
  "sessions.sortToolDur": { zh: "工具耗时", en: "Tool time" },
  "sessions.sortTurns": { zh: "轮次", en: "Turns" },
  "sessions.toolCalls": { zh: "工具调用", en: "Tool calls" },
  "sessions.toolsSub": {
    zh: "基于 Trajectory 完整起止时间戳统计的调用频次与延迟分布",
    en: "Call frequency and true execution duration from trajectory timestamps",
  },
  "sessions.toolsTitle": {
    zh: "高频工具调用与真实耗时",
    en: "High-Frequency Tools & Latency",
  },
  "sessions.topSub": {
    zh: "支持按 Token、对话轮次或工具总耗时排序",
    en: "Sort by total tokens, conversation turns, or total tool duration",
  },
  "sessions.topTitle": { zh: "高消耗会话排行", en: "Top Sessions" },
  "sessions.totalSessions": { zh: "活跃会话数", en: "Active sessions" },
  "sessions.unnamedTool": { zh: "未命名工具", en: "Unnamed tool" },
  "sessions.untitledSession": { zh: "未命名会话", en: "Untitled session" },
  "sources.all": { zh: "全部来源", en: "All sources" },
  "sources.background": { zh: "后台任务", en: "Background" },
  "sources.chat": { zh: "主对话", en: "Chat" },
  "sources.compaction": { zh: "上下文压缩", en: "Compaction" },
  "sources.cron": { zh: "定时任务", en: "Cron" },
  "sources.memory_extract": { zh: "记忆提取", en: "Memory extract" },
  "sources.proactive_care": { zh: "主动关怀", en: "Proactive care" },
  "sources.team": { zh: "团队协作", en: "Team" },
  "split.agent": { zh: "专家", en: "Expert" },
  "split.model": { zh: "模型", en: "Model" },
  "split.provider": { zh: "供应商", en: "Provider" },
  "split.source": { zh: "来源", en: "Source" },
  "split.user": { zh: "用户", en: "User" },
  "tabs.context": { zh: "上下文", en: "Context" },
  "tabs.overview": { zh: "概览", en: "Overview" },
  "tabs.requests": { zh: "请求", en: "Requests" },
  "tabs.sessions": { zh: "会话", en: "Sessions" },
  "trend.clickToIsolate": {
    zh: "点击聚焦 / 取消聚焦",
    en: "Click to isolate / restore",
  },
  "trend.isolatedHint": {
    zh: "已聚焦单项趋势，再次点击恢复全景",
    en: "Series isolated — click again to restore full view",
  },
  "trend.modeArea": { zh: "平滑趋势面积图", en: "Smooth area spline" },
  "trend.modeBar": { zh: "分组堆叠柱图", en: "Stacked bar chart" },
  "trend.subtitle": {
    zh: "点击右侧任意条目可单独聚焦其每日趋势",
    en: "Click any item on the right to isolate its daily trajectory",
  },
  "trend.title": { zh: "时间趋势与维度拆分", en: "Trend & Dimension Split" },
  vsPrevPeriod: { zh: "较上一周期", en: "vs previous period" },
};

/** Resolve a fallback by key for the given UI language (defaults to English). */
export function usageFallback(
  key: string,
  language: string | undefined,
): string {
  const entry = FALLBACKS[key];
  if (!entry) return key;
  return language?.toLowerCase().startsWith("zh") ? entry.zh : entry.en;
}

/**
 * `t()` that injects the Studio fallbacks as `defaultValue`. Locale-bundle keys
 * always take precedence, so promoting these into `locales/*.json` later needs
 * no component changes.
 */
export function useUsageT(): (
  key: string,
  options?: Record<string, unknown>,
) => string {
  const { t, i18n } = useTranslation();
  return useCallback(
    (key: string, options?: Record<string, unknown>): string => {
      const opts = options ?? {};
      const explicit = (opts as { defaultValue?: unknown }).defaultValue;
      return t(key, {
        ...opts,
        defaultValue:
          typeof explicit === "string" && explicit !== ""
            ? explicit
            : usageFallback(key, i18n.language),
      });
    },
    [t, i18n.language],
  );
}
