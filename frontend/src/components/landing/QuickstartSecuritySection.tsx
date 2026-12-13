import { useState } from 'react';
import {
  RiCheckLine,
  RiCpuLine,
  RiDatabase2Line,
  RiFileCopyLine,
  RiKey2Line,
  RiLock2Fill,
  RiShieldCheckFill,
  RiTerminalBoxLine,
  RiWebhookLine,
} from '@remixicon/react';
import { Badge } from '../ui';

const ARCHITECTURE_SPECS = [
  {
    icon: RiDatabase2Line,
    title: 'PostgreSQL 16 Recursive CTEs',
    detail:
      'Traverse 1–6 hops upstream or downstream in under 50ms with pg_trgm GIN indexes for instant fuzzy symbol search.',
  },
  {
    icon: RiShieldCheckFill,
    title: 'RBAC & Rotating JWT Sessions',
    detail:
      'Argon2id password hashing, 15-minute in-memory bearer tokens, 7-day HttpOnly refresh cookies, and admin/viewer roles.',
  },
  {
    icon: RiKey2Line,
    title: 'Scoped CI API Keys',
    detail:
      'Mint personal rg_... keys for automated PR checks via X-API-Key or Authorization headers without sharing user passwords.',
  },
  {
    icon: RiLock2Fill,
    title: 'Encrypted Git Credentials',
    detail:
      'Fernet enc:v1:... secret encryption at rest, ephemeral origin-scoped Git headers, SSRF checks, and automatic log redaction.',
  },
  {
    icon: RiWebhookLine,
    title: 'Verified GitHub & GitLab Webhooks',
    detail:
      'Trigger incremental re-indexing automatically on push and merged PRs with HMAC-SHA256 and X-Gitlab-Token verification.',
  },
  {
    icon: RiCpuLine,
    title: 'Commit-Aware AI Resilience',
    detail:
      'Strict JSON schema validation on Gemini and OpenAI briefs, Redis commit-fingerprint caching, and atomic heuristic fallback.',
  },
];

const QUICKSTART_STEPS = [
  {
    id: 'clone',
    step: '01',
    label: 'Clone repository',
    command: 'git clone https://github.com/kyler004/repograph.git && cd repograph',
  },
  {
    id: 'compose',
    step: '02',
    label: 'Boot PostgreSQL, Redis, API, Worker & UI',
    command: 'docker compose up -d --build',
  },
  {
    id: 'seed',
    step: '03',
    label: 'Seed billing-api + web-portal fixtures',
    command: 'python3 scripts/seed_demo.py',
  },
];

export function QuickstartSecuritySection() {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyText = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => {
        setCopiedId((current) => (current === id ? null : current));
      }, 1800);
    } catch {
      // ignore clipboard denial in restricted environments
    }
  };

  const allCommands = QUICKSTART_STEPS.map((s) => s.command).join('\n');

  return (
    <section id="quickstart" className="scroll-mt-24 space-y-16">
      {/* Header */}
      <div className="max-w-2xl">
        <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
          03 / Self-Hosted Architecture
        </div>
        <h2 className="mt-2.5 text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-ink-primary">
          Production-hardened and ready to self-host in three commands.
        </h2>
        <p className="mt-3 text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
          Keep every line of proprietary source code inside your own VPC or laptop. RepoGraph
          ships as a single Docker Compose stack with zero external SaaS dependencies required.
        </p>
      </div>

      {/* Hairline-divided Architectural Spec Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 border border-border-hairline rounded-[var(--radius-md)] overflow-hidden bg-surface-subtle/40 divide-y md:divide-y-0 md:gap-px md:bg-border-hairline">
        {ARCHITECTURE_SPECS.map((spec) => {
          const Icon = spec.icon;
          return (
            <div key={spec.title} className="bg-canvas p-6">
              <div className="flex items-center gap-2.5">
                <span className="w-7 h-7 rounded-[var(--radius-sm)] bg-surface border border-border-subtle flex items-center justify-center text-cobalt-200">
                  <Icon className="w-4 h-4" />
                </span>
                <h3 className="text-[14px] font-semibold text-ink-primary tracking-[-0.01em]">
                  {spec.title}
                </h3>
              </div>
              <p className="mt-3 text-xs text-ink-secondary leading-relaxed">
                {spec.detail}
              </p>
            </div>
          );
        })}
      </div>

      {/* Quickstart Terminal + System Topology Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-stretch">
        {/* Left: Copyable Terminal Quickstart */}
        <div className="lg:col-span-7 rounded-[var(--radius-md)] bg-shell border border-border-subtle flex flex-col overflow-hidden">
          <div className="px-4 py-3 border-b border-border-hairline flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <RiTerminalBoxLine className="w-4 h-4 text-signal-400" />
              <span className="font-mono text-xs font-medium text-ink-primary">
                docker-compose quickstart
              </span>
            </div>
            <button
              id="quickstart-copy-all-btn"
              type="button"
              onClick={() => copyText('all', allCommands)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[var(--radius-sm)] bg-surface hover:bg-surface-raised border border-border-subtle text-[11px] font-medium text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
            >
              {copiedId === 'all' ? (
                <>
                  <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                  <span className="text-signal-300">Copied all</span>
                </>
              ) : (
                <>
                  <RiFileCopyLine className="w-3.5 h-3.5" />
                  <span>Copy all</span>
                </>
              )}
            </button>
          </div>

          <div className="p-5 flex-1 flex flex-col justify-between space-y-4">
            <div className="space-y-3">
              {QUICKSTART_STEPS.map((item) => (
                <div
                  key={item.id}
                  className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline px-3.5 py-3 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="text-[11px] text-ink-muted flex items-center gap-2">
                      <span className="font-mono text-cobalt-300">{item.step}</span>
                      <span>{item.label}</span>
                    </div>
                    <code className="mt-1 block font-mono text-xs text-ink-primary overflow-x-auto whitespace-nowrap">
                      <span className="text-signal-400 select-none mr-2">$</span>
                      {item.command}
                    </code>
                  </div>

                  <button
                    type="button"
                    aria-label={`Copy step ${item.step}`}
                    onClick={() => copyText(item.id, item.command)}
                    className="h-7 w-7 shrink-0 rounded-[var(--radius-xs)] border border-border-hairline hover:border-border-strong bg-surface-subtle hover:bg-surface text-ink-muted hover:text-ink-primary inline-flex items-center justify-center transition-colors cursor-pointer"
                  >
                    {copiedId === item.id ? (
                      <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                    ) : (
                      <RiFileCopyLine className="w-3.5 h-3.5" />
                    )}
                  </button>
                </div>
              ))}
            </div>

            <div className="pt-3 border-t border-border-hairline flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
              <span>
                Web UI runs at <code className="font-mono text-ink-primary">:3000</code> · FastAPI
                OpenAPI docs at <code className="font-mono text-ink-primary">:8000/docs</code>
              </span>
              <Badge variant="signal" mono>
                Zero external telemetry
              </Badge>
            </div>
          </div>
        </div>

        {/* Right: Clean Architectural Stack Diagram */}
        <div className="lg:col-span-5 rounded-[var(--radius-md)] bg-surface-subtle border border-border-subtle p-5 flex flex-col justify-between">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              System Topology
            </div>
            <h3 className="mt-1 text-sm font-semibold text-ink-primary">
              Five-container Docker Compose stack
            </h3>
          </div>

          <div className="my-5 space-y-2.5 font-mono">
            <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-subtle px-4 py-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-ink-primary">
                  React 19 + Cytoscape.js
                </span>
                <Badge variant="cobalt" mono>
                  :3000
                </Badge>
              </div>
              <div className="mt-1 text-[11px] text-ink-muted">
                Dagre / fCoSE canvas · Fuzzy Cmd+K · Shiki source
              </div>
            </div>

            <div className="flex items-center justify-center gap-2 text-[10px] text-ink-muted py-0.5">
              <span>↓ REST / JSON · JWT + HttpOnly Cookie</span>
            </div>

            <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-subtle px-4 py-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-ink-primary">FastAPI Gateway</span>
                <Badge variant="signal" mono>
                  :8000
                </Badge>
              </div>
              <div className="mt-1 text-[11px] text-ink-muted">
                /repos · /symbols · /graph · /diagnostics · /ai
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[10px] text-ink-muted text-center py-0.5">
              <span>↙ Recursive CTE</span>
              <span>↘ Enqueue Job</span>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3">
                <div className="text-xs font-semibold text-ink-primary">PostgreSQL 16</div>
                <div className="mt-1 text-[10.5px] text-ink-muted leading-snug">
                  graph_nodes · graph_edges · pg_trgm
                </div>
              </div>
              <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3">
                <div className="text-xs font-semibold text-ink-primary">Redis 7 + Celery</div>
                <div className="mt-1 text-[10.5px] text-ink-muted leading-snug">
                  Tree-sitter · Git diff · AI cache
                </div>
              </div>
            </div>
          </div>

          <div className="text-[11px] text-ink-muted">
            Supports Python, TypeScript/TSX, and JavaScript/JSX out of the box.
          </div>
        </div>
      </div>
    </section>
  );
}
