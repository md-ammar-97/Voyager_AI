import { useEffect, useState } from 'react'

const CONFIG_SNIPPET = `{
  "mcpServers": {
    "voyager-ai": {
      "command": "python",
      "args": ["-m", "mcp.server_stdio"],
      "cwd": "/path/to/Multi_Agent_Travel_Planner",
      "env": {
        "VOYAGER_API_BASE_URL": "http://localhost:8001"
      }
    }
  }
}`

const TABS = [
  {
    id: 'claude-desktop',
    label: 'Claude Desktop',
    icon: 'chat',
    configFile: '~/Library/Application Support/Claude/claude_desktop_config.json',
    configFileWin: '%APPDATA%\\Claude\\claude_desktop_config.json',
    steps: [
      'Make sure the Voyager AI backend is running on port 8001.',
      'Open Claude Desktop → Settings → Developer → Edit Config.',
      'Add the JSON snippet below to the "mcpServers" object.',
      'Restart Claude Desktop.',
      'In a new conversation, ask Claude: "Plan a 5-day trip to Tokyo for $2,000."',
    ],
  },
  {
    id: 'claude-code',
    label: 'Claude Code',
    icon: 'terminal',
    configFile: '~/.claude/mcp_servers.json',
    configFileWin: '%USERPROFILE%\\.claude\\mcp_servers.json',
    steps: [
      'Make sure the Voyager AI backend is running on port 8001.',
      'Run: claude mcp add voyager-ai python -- -m mcp.server_stdio',
      'Or manually add the JSON snippet to your Claude Code MCP config.',
      'Restart your Claude Code session.',
      'The voyager-ai tools will appear automatically in tool calls.',
    ],
  },
  {
    id: 'cursor',
    label: 'Cursor',
    icon: 'code',
    configFile: '.cursor/mcp.json (project root)',
    configFileWin: '.cursor/mcp.json (project root)',
    steps: [
      'Make sure the Voyager AI backend is running on port 8001.',
      'Create or open .cursor/mcp.json in your project root.',
      'Add the JSON snippet below.',
      'Restart Cursor or reload the MCP extension.',
      'Open Agent mode and ask it to plan a trip using Voyager AI.',
    ],
  },
]

interface MCPSetupModalProps {
  onClose: () => void
}

export function MCPSetupModal({ onClose }: MCPSetupModalProps) {
  const [activeTab, setActiveTab] = useState(TABS[0].id)
  const [copied, setCopied] = useState(false)

  const tab = TABS.find((t) => t.id === activeTab)!

  const copySnippet = async () => {
    try {
      await navigator.clipboard.writeText(CONFIG_SNIPPET)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // fallback: select the textarea
    }
  }

  // Close on Escape
  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [onClose])

  // Prevent body scroll while open
  useEffect(() => {
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = '' }
  }, [])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60"
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div className="relative bg-surface-white w-full max-w-2xl max-h-[90vh] overflow-y-auto shadow-2xl border border-outline">
        {/* Header */}
        <div className="flex items-start justify-between px-6 pt-6 pb-4 border-b border-outline">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="material-symbols-outlined text-primary">hub</span>
              <h2 className="font-serif text-headline-sm text-primary">MCP Setup Guide</h2>
            </div>
            <p className="text-body-sm text-on-surface-variant">
              Connect Voyager AI as an MCP server to your AI assistant.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1 text-on-surface-variant hover:text-primary transition-colors ml-4 flex-shrink-0"
            aria-label="Close"
          >
            <span className="material-symbols-outlined text-xl">close</span>
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-outline">
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              className={`flex items-center gap-2 px-5 py-3 text-label font-medium tracking-wide uppercase transition-colors border-b-2 -mb-px ${
                activeTab === t.id
                  ? 'border-primary text-primary'
                  : 'border-transparent text-on-surface-variant hover:text-primary'
              }`}
            >
              <span className="material-symbols-outlined text-base">{t.icon}</span>
              {t.label}
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="px-6 py-6">
          {/* Steps */}
          <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-4">
            Setup steps
          </h3>
          <ol className="space-y-3 mb-8">
            {tab.steps.map((step, i) => (
              <li key={i} className="flex gap-3 text-body-sm text-on-surface">
                <span className="font-serif text-primary font-semibold flex-shrink-0 w-5">{i + 1}.</span>
                <span>{step}</span>
              </li>
            ))}
          </ol>

          {/* Config snippet */}
          <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-2">
            Config snippet
          </h3>
          <p className="text-body-sm text-on-surface-variant mb-3">
            Add to:{' '}
            <code className="bg-surface-container px-1.5 py-0.5 text-xs font-mono border border-outline">
              {tab.configFile}
            </code>
          </p>
          <div className="relative">
            <pre className="bg-on-surface text-white text-xs font-mono p-4 overflow-x-auto leading-relaxed">
              {CONFIG_SNIPPET}
            </pre>
            <button
              onClick={copySnippet}
              className={`absolute top-2 right-2 flex items-center gap-1 px-3 py-1.5 text-xs font-semibold transition-colors ${
                copied
                  ? 'bg-sage-safe text-white'
                  : 'bg-surface-white text-on-surface hover:bg-surface-container border border-outline'
              }`}
            >
              <span className="material-symbols-outlined text-sm">{copied ? 'check' : 'content_copy'}</span>
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>

          {/* Available tools */}
          <div className="mt-8 p-4 bg-surface-container border border-outline">
            <h4 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
              Available MCP tools
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {[
                { name: 'plan_trip', desc: 'Parse a trip brief and create a plan' },
                { name: 'get_plan_status', desc: 'Poll agent progress (% complete)' },
                { name: 'get_itinerary', desc: 'Retrieve the completed day-by-day plan' },
                { name: 'refine_plan', desc: 'Apply a nudge to an existing plan' },
                { name: 'request_delivery', desc: 'Deliver PDF via email or Telegram' },
              ].map(({ name, desc }) => (
                <div key={name} className="flex gap-2">
                  <code className="text-xs font-mono bg-surface-white px-1.5 py-0.5 border border-outline text-primary flex-shrink-0">
                    {name}
                  </code>
                  <span className="text-xs text-on-surface-variant">{desc}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 pb-6 flex justify-end">
          <button
            onClick={onClose}
            className="px-6 py-2.5 bg-primary text-white text-label font-semibold tracking-widest uppercase hover:bg-on-surface transition-colors"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  )
}
