import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  RiArrowRightLine,
  RiCodeSSlashLine,
  RiGitBranchLine,
  RiLinkM,
} from '@remixicon/react';
import { Badge } from '../ui';

type PassId = 'pass1' | 'pass2' | 'pass3';

interface PipelinePass {
  id: PassId;
  step: string;
  title: string;
  summary: string;
  badge: string;
  icon: typeof RiCodeSSlashLine;
}

const PASSES: PipelinePass[] = [
  {
    id: 'pass1',
    step: 'Pass 01',
    title: 'AST & Route Extraction',
    summary:
      'Compare git blob_sha hashes to skip unchanged files, then parse Python and TypeScript ASTs with Tree-sitter to emit symbol nodes and normalized endpoints.',
    badge: 'tree-sitter + blob_sha',
    icon: RiCodeSSlashLine,
  },
  {
    id: 'pass2',
    step: 'Pass 02',
    title: 'Intra-Repo Resolution',
    summary:
      'Match transient unresolved_references against tsconfig.json path aliases (@/api/*) and Python module imports to materialize IMPORTS, INHERITS, and CALLS edges.',
    badge: 'tsconfig + module graph',
    icon: RiGitBranchLine,
  },
  {
    id: 'pass3',
    step: 'Pass 03',
    title: 'Cross-Repo Contract Stitching',
    summary:
      'Normalize fetch(), axios, and typed client calls into canonical HTTP templates and stitch them to FastAPI, Flask, and Express handlers via CALLS_API edges.',
    badge: 'is_cross_repo = TRUE',
    icon: RiLinkM,
  },
];

export function PipelineSection() {
  const [activePass, setActivePass] = useState<PassId>('pass1');

  return (
    <section id="pipeline" className="scroll-mt-24">
      <div className="max-w-2xl">
        <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
          01 / Indexing Pipeline
        </div>
        <h2 className="mt-2.5 text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-ink-primary">
          Three deterministic passes from raw Git to cross-repo contracts.
        </h2>
        <p className="mt-3 text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
          Celery workers clone shallow single branches, skip unmodified blobs via{' '}
          <code className="font-mono text-xs text-ink-primary">git hash-object</code>, and resolve
          cross-service HTTP contracts inside PostgreSQL without running project code.
        </p>
      </div>

      <div className="mt-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left: Interactive Pass Selector */}
        <div className="lg:col-span-5 divide-y divide-border-hairline border-y border-border-hairline">
          {PASSES.map((pass) => {
            const active = activePass === pass.id;
            const Icon = pass.icon;
            return (
              <button
                key={pass.id}
                id={`pipeline-step-${pass.id}`}
                type="button"
                onClick={() => setActivePass(pass.id)}
                className={`relative w-full text-left py-5 px-4 transition-colors cursor-pointer ${
                  active ? 'bg-surface-subtle/80' : 'hover:bg-surface-subtle/40'
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="pipeline-active-bar"
                    transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                    className="absolute left-0 top-3 bottom-3 w-[2px] rounded-full bg-signal-400"
                    aria-hidden="true"
                  />
                )}
                <div className="flex items-center justify-between gap-3">
                  <span className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                    <Icon
                      className={`w-3.5 h-3.5 ${active ? 'text-signal-400' : 'text-ink-muted'}`}
                    />
                    <span>{pass.step}</span>
                  </span>
                  <Badge variant={active ? 'cobalt' : 'navy'} mono>
                    {pass.badge}
                  </Badge>
                </div>
                <h3 className="mt-2 text-[15px] font-semibold text-ink-primary tracking-[-0.015em]">
                  {pass.title}
                </h3>
                <p className="mt-1.5 text-xs text-ink-secondary leading-relaxed">
                  {pass.summary}
                </p>
              </button>
            );
          })}
        </div>

        {/* Right: Animated Specimen Stage */}
        <div className="lg:col-span-7 rounded-[var(--radius-md)] bg-surface-subtle border border-border-subtle overflow-hidden">
          <div className="px-4 py-3 border-b border-border-hairline bg-shell flex items-center justify-between gap-2">
            <span className="font-mono text-[11px] text-ink-secondary">
              {PASSES.find((p) => p.id === activePass)?.step} — Worker Output
            </span>
            <span className="font-mono text-[10px] text-ink-muted">
              repograph.index_repository
            </span>
          </div>

          <div className="p-5 min-h-[300px] flex flex-col justify-center">
            <AnimatePresence mode="wait">
              {activePass === 'pass1' && (
                <motion.div
                  key="pass1"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                  className="space-y-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono pb-3 border-b border-border-hairline">
                    <span className="text-ink-secondary">
                      blob_sha diff: <span className="text-signal-300">2 changed</span> /{' '}
                      <span className="text-ink-muted">14 unchanged skipped</span>
                    </span>
                    <Badge variant="signal" mono>
                      Tree-sitter AST
                    </Badge>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-stretch">
                    <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3.5 font-mono text-[11px] leading-relaxed">
                      <div className="text-[10px] uppercase tracking-[0.08em] text-ink-muted mb-2">
                        app/routes/invoices.py
                      </div>
                      <div>
                        <span className="text-bridge-300">@router.post(</span>
                        <span className="text-signal-300">&quot;/&#123;invoice_id&#125;/pay&quot;</span>
                        <span className="text-bridge-300">)</span>
                      </div>
                      <div>
                        <span className="text-cobalt-300">def </span>
                        <span className="text-azure-300">pay_invoice</span>
                        <span className="text-ink-primary">(invoice_id: str, ...):</span>
                      </div>
                      <div className="text-ink-secondary pl-3">
                        return process_invoice_payment(...)
                      </div>
                    </div>

                    <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3.5 font-mono text-[11px] leading-relaxed">
                      <div className="text-[10px] uppercase tracking-[0.08em] text-ink-muted mb-2">
                        Emitted graph_nodes Row
                      </div>
                      <div className="text-ink-secondary">
                        node_type: <span className="text-azure-300">&quot;api_endpoint&quot;</span>
                      </div>
                      <div className="text-ink-secondary">
                        name: <span className="text-ink-primary">&quot;pay_invoice&quot;</span>
                      </div>
                      <div className="text-ink-secondary">
                        normalized_route:{' '}
                        <span className="text-bridge-300">&quot;POST /invoices/:param/pay&quot;</span>
                      </div>
                      <div className="text-ink-secondary">
                        lines: <span className="text-ink-primary tabular-nums">29..31</span>
                      </div>
                    </div>
                  </div>
                </motion.div>
              )}

              {activePass === 'pass2' && (
                <motion.div
                  key="pass2"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                  className="space-y-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono pb-3 border-b border-border-hairline">
                    <span className="text-ink-secondary">
                      tsconfig.json path alias: <span className="text-cobalt-200">@/* → src/*</span>
                    </span>
                    <Badge variant="azure" mono>
                      CALLS + IMPORTS
                    </Badge>
                  </div>

                  <div className="space-y-2.5 font-mono text-[11.5px]">
                    {[
                      {
                        from: 'InvoiceList.tsx:17',
                        rel: 'IMPORTS',
                        to: 'useInvoices.ts:9',
                        edgeTone: 'text-ink-muted',
                      },
                      {
                        from: 'useInvoices.ts:27',
                        rel: 'CALLS',
                        to: 'client.ts:payInvoice',
                        edgeTone: 'text-azure-300',
                      },
                      {
                        from: 'invoices.py:31',
                        rel: 'CALLS',
                        to: 'billing_service.py:process_invoice_payment',
                        edgeTone: 'text-azure-300',
                      },
                      {
                        from: 'billing_service.py:39',
                        rel: 'CALLS',
                        to: 'payment_gateway.py:charge_card',
                        edgeTone: 'text-signal-300',
                      },
                    ].map((row, i) => (
                      <div
                        key={i}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline"
                      >
                        <span className="text-ink-primary">{row.from}</span>
                        <span className={`inline-flex items-center gap-1.5 text-[10px] ${row.edgeTone}`}>
                          <RiArrowRightLine className="w-3 h-3" />
                          <span>{row.rel}</span>
                          <RiArrowRightLine className="w-3 h-3" />
                        </span>
                        <span className="text-ink-secondary">{row.to}</span>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}

              {activePass === 'pass3' && (
                <motion.div
                  key="pass3"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                  className="space-y-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono pb-3 border-b border-border-hairline">
                    <span className="text-ink-secondary">
                      Contract Linker: <span className="text-bridge-300">2 cross-repo bridges</span>
                    </span>
                    <Badge variant="amber" mono>
                      CALLS_API
                    </Badge>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-11 gap-3 items-center font-mono text-[11px]">
                    <div className="md:col-span-5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3.5">
                      <div className="flex items-center gap-1.5 text-[10px] text-cobalt-200 mb-1.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-cobalt-400" />
                        <span>web-portal · axios</span>
                      </div>
                      <div className="text-ink-primary">
                        apiClient.post(
                        <span className="text-signal-300">`/invoices/$&#123;id&#125;/pay`</span>)
                      </div>
                      <div className="mt-2 text-[10px] text-ink-muted">
                        Normalized: <span className="text-bridge-300">POST /invoices/:param/pay</span>
                      </div>
                    </div>

                    <div className="md:col-span-1 flex items-center justify-center text-bridge-400 py-1">
                      <RiLinkM className="w-4 h-4" />
                    </div>

                    <div className="md:col-span-5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline p-3.5">
                      <div className="flex items-center gap-1.5 text-[10px] text-signal-300 mb-1.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-signal-400" />
                        <span>billing-api · FastAPI</span>
                      </div>
                      <div className="text-ink-primary">
                        @router.post(<span className="text-signal-300">&quot;/&#123;invoice_id&#125;/pay&quot;</span>)
                      </div>
                      <div className="mt-2 text-[10px] text-ink-muted">
                        Confidence: <span className="text-ink-primary tabular-nums">1.00</span> ·
                        is_cross_repo: <span className="text-bridge-300">TRUE</span>
                      </div>
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </section>
  );
}
