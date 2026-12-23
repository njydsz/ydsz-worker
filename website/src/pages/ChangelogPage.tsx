import { useState } from 'react'
import { useLanguage } from '../context/LanguageContext'

interface ChangeItem {
  text: string
}

interface ChangeGroup {
  labelKey: string
  icon: string
  color: string
  items: ChangeItem[]
}

interface VersionEntry {
  version: string
  codename: string
  date: string
  summary: string
  groups: ChangeGroup[]
}

const VERSIONS: VersionEntry[] = [
  {
    version: '0.5.261223',
    codename: '会话模式与 Windows 服务',
    date: '2026-12-23',
    summary: '聊天会话模式菜单与 ACP 会话模式路由、Windows 服务安装与生命周期管理、电脑操控守卫、密钥字段工具与 PG 知识图谱、记忆可视化回顾。',
    groups: [
      {
        labelKey: 'cl.new',
        icon: '✨',
        color: 'yuanbao',
        items: [
          { text: '聊天会话模式（Session Mode）菜单与 ACP 会话模式路由' },
          { text: 'Windows 服务：安装 / 卸载 / 状态与启动生命周期管理（service CLI、launch 停机 Hook）' },
          { text: '电脑操控守卫：活动检测、开关与共享资产防护' },
          { text: 'infra/utils/secret_fields 密钥字段工具；PostgreSQL 知识图谱与沙箱后端加固' },
          { text: '记忆可视化回顾（visual review）与 Webauthn 设置样式刷新' },
        ],
      },
    ],
  },
  {
    version: '0.4.261223',
    codename: '电脑操控与部署',
    date: '2026-12-23',
    summary: '电脑操控与宿主控制面、Tailscale 组网、远程备份、桌面端流 API、deploy/ Docker + Helm 部署包、office-documents 技能。',
    groups: [
      {
        labelKey: 'cl.new',
        icon: '✨',
        color: 'yuanbao',
        items: [
          { text: '电脑操控（Computer Use）：agent 工具链、状态/安装/权限/目标端点与内置技能 open-computer-use' },
          { text: 'Tailscale 组网：守护进程、OAuth 登录、租约与内置插件（管理员 opt-in）' },
          { text: '远程备份：S3 / WebDAV provider、自动远程备份与恢复守卫' },
          { text: '桌面端流 API 与 deploy/ 部署包（Docker Compose 全套 + Helm chart ydsz）' },
          { text: '内置技能 office-documents；连接器新增 open-computer-use（目录 53 种）' },
        ],
      },
      {
        labelKey: 'cl.change',
        icon: '🔄',
        color: 'blue',
        items: [
          { text: '移动端：移除 infra/mobile 宿主探针包，保留移动 API（能力默认关闭）' },
          { text: '备份子系统刷新（auto/manifest/pg_dump/snapshot/system_archive/workspace_archive）' },
        ],
      },
    ],
  },
  {
    version: '0.3.261223',
    codename: '安全与协同',
    date: '2026-12-23',
    summary: 'MFA/Passkey、用户组授权、会话共享、工作区 Git 与检查点、主题与插件 App、用量分析、腾讯云 CLS、5 个新连接器。',
    groups: [
      {
        labelKey: 'cl.new',
        icon: '✨',
        color: 'yuanbao',
        items: [
          { text: 'MFA / WebAuthn：TOTP、Passkey 免密登录、恢复码与设备凭证' },
          { text: '用户组与资源级授权；邀请增强（次数上限 / 兑换记录 / 默认专家模板）' },
          { text: '会话只读分享链接；工作区 Git 集成与每轮文件检查点、断点续跑' },
          { text: '主题包与插件前端 App；Token 用量分析；记忆共享；ACP Host 与受管代理' },
          { text: '腾讯云 CLS 可观测与 cls CLI；新增 gitea / cnb / eastmoney-mxds / ragflow / wps-knowledgebase 连接器' },
        ],
      },
      {
        labelKey: 'cl.change',
        icon: '🔄',
        color: 'blue',
        items: [
          { text: 'DB schema 水位 22 → 32（迁移 023–032）' },
          { text: '图标体系与 PWA / 桌面素材刷新' },
        ],
      },
      {
        labelKey: 'cl.fix',
        icon: '🐛',
        color: 'red',
        items: [
          { text: '轨迹投影修复；SSRF 与宿主目录加固；供应商引用校验' },
        ],
      },
    ],
  },
  {
    version: '0.2.261222',
    codename: '通道与审批',
    date: '2026-12-22',
    summary: '12 类 IM 通道与原生审批卡片、Slack / WhatsApp、共享资产防护、供应商删除保护。',
    groups: [
      {
        labelKey: 'cl.new',
        icon: '✨',
        color: 'yuanbao',
        items: [
          { text: '飞书 / 钉钉 / 企微 / QQ / Telegram 原生审批与提问卡片' },
          { text: 'Slack（Socket Mode / Events API）与 WhatsApp（Cloud API / WAHA / Evolution）通道' },
          { text: '共享专家资产防护与供应商删除保护' },
        ],
      },
    ],
  },
  {
    version: 'Unreleased',
    codename: '开发中',
    date: '—',
    summary: '正在开发中的功能与修复，将在下一个版本发布。',
    groups: [
      {
        labelKey: 'cl.new',
        icon: '✨',
        color: 'yuanbao',
        items: [
          { text: 'Agent 记忆系统：长期记忆存储 + 语义检索 + 自动摘要' },
          { text: '多模态输入：图片理解 + 语音转文字 + 文件解析' },
        ],
      },
      {
        labelKey: 'cl.change',
        icon: '🔄',
        color: 'blue',
        items: [
          { text: 'Streaming API 重构：统一 SSE 事件格式，提升前端消费效率' },
          { text: '配置热重载：无需重启即可生效 Agent 与模型配置变更' },
        ],
      },
      {
        labelKey: 'cl.fix',
        icon: '🐛',
        color: 'red',
        items: [
          { text: '修复 Agent 在高并发下工具调用顺序不确定的问题' },
          { text: '修复 Dashboard 在移动端 Safari 下的触摸滚动冲突' },
        ],
      },
    ],
  },
]

const COLOR_MAP: Record<string, { bg: string; border: string; text: string; badge: string; dot: string }> = {
  yuanbao: {
    bg: 'bg-yuanbao-500/10',
    border: 'border-yuanbao-500/20',
    text: 'text-yuanbao-400',
    badge: 'bg-yuanbao-500/10 text-yuanbao-400 border-yuanbao-500/20',
    dot: 'bg-yuanbao-400',
  },
  blue: {
    bg: 'bg-blue-500/10',
    border: 'border-blue-500/20',
    text: 'text-blue-400',
    badge: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
    dot: 'bg-blue-400',
  },
  red: {
    bg: 'bg-red-500/10',
    border: 'border-red-500/20',
    text: 'text-red-400',
    badge: 'bg-red-500/10 text-red-400 border-red-500/20',
    dot: 'bg-red-400',
  },
  amber: {
    bg: 'bg-amber-500/10',
    border: 'border-amber-500/20',
    text: 'text-amber-400',
    badge: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
    dot: 'bg-amber-400',
  },
}

function EmptyStateSvg() {
  return (
    <svg className="w-24 h-24 mx-auto mb-6 text-yuanbao-500/20" viewBox="0 0 96 96" fill="none">
      <circle cx="48" cy="48" r="44" stroke="currentColor" strokeWidth="2" opacity="0.2" />
      <circle cx="48" cy="48" r="36" fill="currentColor" opacity="0.04" />
      <rect x="32" y="30" width="32" height="36" rx="4" stroke="currentColor" strokeWidth="2" opacity="0.3" />
      <line x1="38" y1="40" x2="58" y2="40" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity="0.3" />
      <line x1="38" y1="48" x2="58" y2="48" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity="0.2" />
      <line x1="38" y1="56" x2="52" y2="56" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity="0.15" />
      <circle cx="48" cy="24" r="6" stroke="currentColor" strokeWidth="2" opacity="0.25" />
    </svg>
  )
}

export default function ChangelogPage() {
  const { t } = useLanguage()
  const [activeVersion, setActiveVersion] = useState<string>(VERSIONS[0].version)

  const current = VERSIONS.find((v) => v.version === activeVersion) ?? VERSIONS[0]
  const currentIdx = VERSIONS.findIndex((v) => v.version === activeVersion)

  return (
    <div className="py-16 lg:py-24">
      <div className="container-page">
        {/* Header */}
        <div className="text-center mb-12">
          <span className="section-label mb-4">{t('cl.title')}</span>
          <h1 className="heading-xl mt-4 mb-3">
            <span className="text-gradient">Changelog</span>
          </h1>
          <p className="text-white/60 text-lg">
            {t('cl.subtitle')}
          </p>
        </div>

        {/* Content Layout: Left Nav + Right Details */}
        <div className="flex flex-col lg:flex-row gap-8">
          {/* Left Sidebar - Version List (1/4 sticky) */}
          <aside className="lg:w-1/4 shrink-0">
            <div className="lg:sticky lg:top-24">
              <h2 className="text-white/40 text-xs font-semibold uppercase tracking-wider mb-4 px-1">
                {t('cl.version_list')}
              </h2>
              <nav className="space-y-2">
                {VERSIONS.map((v) => (
                  <button
                    key={v.version}
                    onClick={() => setActiveVersion(v.version)}
                    className={`w-full text-left px-4 py-3 rounded-xl transition-all duration-200 border group ${
                      activeVersion === v.version
                        ? 'bg-yuanbao-500/10 border-yuanbao-500/30'
                        : 'bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.05] hover:border-white/[0.1]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span
                          className={`w-2 h-2 rounded-full transition-colors ${
                            activeVersion === v.version ? 'bg-yuanbao-400' : 'bg-white/20 group-hover:bg-white/40'
                          }`}
                        />
                        <span
                          className={`font-mono font-semibold text-sm transition-colors ${
                            activeVersion === v.version ? 'text-yuanbao-400' : 'text-white/70 group-hover:text-white'
                          }`}
                        >
                          {v.version}
                        </span>
                      </div>
                      <span className="text-xs text-white/40">{v.date}</span>
                    </div>
                    <div
                      className={`text-xs mt-0.5 ml-4 transition-colors ${
                        activeVersion === v.version ? 'text-white/50' : 'text-white/30 group-hover:text-white/50'
                      }`}
                    >
                      {v.codename} · {v.groups.reduce((n, g) => n + g.items.length, 0)} {t('cl.changes_count')}
                    </div>
                  </button>
                ))}
              </nav>
            </div>
          </aside>

          {/* Right Content - Version Details (3/4) */}
          <div className="lg:w-3/4 min-w-0">
            <div className="card-glass p-8 relative overflow-hidden">
              {/* Background decoration */}
              <svg className="absolute -top-8 -right-8 w-40 h-40 opacity-5" viewBox="0 0 160 160" fill="none">
                <circle cx="80" cy="80" r="80" fill="#22c55e" />
                <circle cx="100" cy="60" r="40" fill="#4ade80" opacity="0.5" />
              </svg>

              {/* Version Header */}
              <div className="relative flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
                <div>
                  <div className="flex items-center gap-3 mb-2">
                    <h2 className="text-2xl font-bold text-white">{current.version}</h2>
                    <span className="px-2.5 py-0.5 rounded-full bg-yuanbao-500/10 border border-yuanbao-500/20 text-yuanbao-400 text-xs font-medium">
                      代号：{current.codename}
                    </span>
                    <span className="text-xs text-white/30 font-mono">{current.date}</span>
                  </div>
                  <p className="text-white/60 text-sm">{current.summary}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-xs text-white/30">v{currentIdx + 1}/{VERSIONS.length}</span>
                  <a
                    href="https://github.com/ydsz-buddy/ydsz-worker/releases"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-secondary text-sm !px-4 !py-2"
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
                    </svg>
                    全部 Release
                  </a>
                </div>
              </div>

              {/* Divider */}
              <div className="border-t border-white/[0.06] pt-6 space-y-8">
                {current.groups.map((group) => {
                  const colors = COLOR_MAP[group.color] ?? COLOR_MAP.yuanbao
                  return (
                    <div key={group.labelKey}>
                      <div className="flex items-center gap-2 mb-4">
                        <span className="text-lg">{group.icon}</span>
                        <h3 className={`font-semibold ${colors.text}`}>{t(group.labelKey)}</h3>
                        <span className={`px-2 py-0.5 rounded-full text-xs border ${colors.badge}`}>
                          {group.items.length}
                        </span>
                      </div>
                      <ul className="space-y-3">
                        {group.items.map((item, idx) => (
                          <li
                            key={idx}
                            className="flex items-start gap-3 text-white/70 text-sm leading-relaxed"
                          >
                            <span className={`w-1.5 h-1.5 rounded-full mt-2 shrink-0 ${colors.dot}`} />
                            {item.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Empty history placeholder */}
            <div className="mt-8 card-glass p-12 text-center">
              <EmptyStateSvg />
              <p className="text-base text-white/45 mb-1.5">暂无历史版本记录</p>
              <p className="text-[13px] text-white/30">版本发布后将在此展示</p>
            </div>

            {/* Version Navigation */}
            <div className="flex items-center justify-between mt-6">
              {currentIdx > 0 ? (
                <button
                  onClick={() => setActiveVersion(VERSIONS[currentIdx - 1].version)}
                  className="btn-ghost"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
                  </svg>
                  <span className="text-sm">{VERSIONS[currentIdx - 1].version}</span>
                </button>
              ) : <div />}
              {currentIdx < VERSIONS.length - 1 ? (
                <button
                  onClick={() => setActiveVersion(VERSIONS[currentIdx + 1].version)}
                  className="btn-ghost"
                >
                  <span className="text-sm">{VERSIONS[currentIdx + 1].version}</span>
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                  </svg>
                </button>
              ) : <div />}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
