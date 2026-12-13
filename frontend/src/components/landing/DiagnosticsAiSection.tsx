import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  RiAlertLine,
  RiBugLine,
  RiCheckLine,
  RiFileCopyLine,
  RiLinkM,
  RiLoopLeftLine,
  RiSparkling2Fill,
} from '@remixicon/react';
import { Badge } from '../ui';

type DiagTab = 'bridges' | 'orphans' | 'dead' | 'cycles';

const DIAG_TABS: Array<{ id: DiagTab; label: string; count: number }> = [
  { id: 'bridges', label: 'Bridges', count: 5 },
  { id: 'orphans', label: 'Orphans', count: 1 },
  { id: 'dead', label: 'Dead Code', count: 1 },
  { id: 'cycles', label: 'Cycles', count: 1 },
];

const PR_CHECKLIST_MARKDOWN = `- [ ] Add default \`idempotency_key: str | None = None\` before requiring it in \`pay_invoice\`
- [ ] Pass \`idempotency_key\` header/body from \`web-portal/src/api/client.ts:payInvoice\`
- [ ] Re-test \`useInvoices.settleInvoice\` and \`InvoiceList\` checkout flow`;

export function DiagnosticsAiSection() {
  const [diagTab, setDiagTab] = useState<DiagTab>('orphans');
  const [copiedChecklist, setCopiedChecklist] = useState(false);

  const handleCopyChecklist = async () => {
    try {
      await navigator.clipboard.writeText(PR_CHECKLIST_MARKDOWN);
      setCopiedChecklist(true);
      window.setTimeout(() => setCopiedChecklist(false), 1800);
    } catch {
      // ignore clipboard denial in headless contexts
    }
  };

  return (
    <section id="diagnostics" className="scroll-mt-24">
      <div className="max-w-2xl">
        <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
          02 / Architectural Intelligence
        </div>
        <h2 className="mt-2.5 text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-ink-primary">
          Catch orphaned endpoints, dead symbols, and breaking PRs before merge.
        </h2>
        <p className="mt-3 text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
          Surface graph-wide hygiene findings directly alongside Antigravity AI refactoring
          briefs with schema-validated severity ratings and atomic heuristic fallback.
        </p>
      </div>

      <div className="mt-10 grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: Architectural Diagnostics Panel Showcase */}
        <div className="lg:col-span-6 rounded-[var(--radius-md)] bg-surface-subtle border border-border-subtle flex flex-col overflow-hidden">
          <div className="px-5 py-4 border-b border-border-hairline bg-shell flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[13px] font-semibold text-ink-primary">
                Architectural Diagnostics
              </h3>
              <p className="mt-0.5 text-xs text-ink-muted">
                GET /api/v1/diagnostics/* across indexed repositories
              </p>
            </div>
            <Badge variant="navy" mono>
              2 repos
            </Badge>
          </div>

          <div className="px-5 pt-3.5 pb-3 border-b border-border-hairline">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
              {DIAG_TABS.map((tab) => {
                const active = diagTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    id={`landing-diag-tab-${tab.id}`}
                    type="button"
                    onClick={() => setDiagTab(tab.id)}
                    className={`relative px-2.5 py-1.5 rounded-[var(--radius-sm)] text-[11px] font-medium flex items-center justify-between transition-colors cursor-pointer ${
                      active ? 'text-ink-primary' : 'text-ink-muted hover:text-ink-primary'
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="diag-showcase-pill"
                        transition={{ type: 'spring', stiffness: 400, damping: 30 }}
                        className="absolute inset-0 rounded-[var(--radius-sm)] bg-cobalt-600/22 border border-cobalt-400/30"
                      />
                    )}
                    <span className="relative z-10 truncate">{tab.label}</span>
                    <span className="relative z-10 font-mono text-[10px] tabular-nums px-1.5 py-0.5 rounded-[4px] bg-canvas/70 text-ink-secondary">
                      {tab.count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="p-5 flex-1 flex flex-col justify-between">
            <AnimatePresence mode="wait">
              {diagTab === 'bridges' && (
                <motion.div
                  key="bridges"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="divide-y divide-border-hairline border-y border-border-hairline"
                >
                  {[
                    {
                      route: 'POST /invoices/:param/pay',
                      flow: 'web-portal:payInvoice → billing-api:pay_invoice',
                    },
                    {
                      route: 'GET /invoices/:param',
                      flow: 'web-portal:fetchInvoiceById → billing-api:get_invoice',
                    },
                    {
                      route: 'GET /customers/:param',
                      flow: 'web-portal:fetchCustomer → billing-api:get_customer',
                    },
                  ].map((b) => (
                    <div key={b.route} className="py-3">
                      <div className="flex items-center gap-1.5 text-xs font-mono text-bridge-300">
                        <RiLinkM className="w-3.5 h-3.5 text-bridge-400 shrink-0" />
                        <span>{b.route}</span>
                      </div>
                      <div className="mt-1 text-[11px] font-mono text-ink-muted truncate">
                        {b.flow}
                      </div>
                    </div>
                  ))}
                </motion.div>
              )}

              {diagTab === 'orphans' && (
                <motion.div
                  key="orphans"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="space-y-3"
                >
                  <div className="py-3 px-3.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline border-l-2 border-l-crimson-400">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-mono text-crimson-300">
                        <RiAlertLine className="w-3.5 h-3.5 text-crimson-400 shrink-0" />
                        <span>DELETE /invoices/:param/archive</span>
                      </div>
                      <Badge variant="crimson" mono>
                        0 callers
                      </Badge>
                    </div>
                    <div className="mt-1.5 text-xs font-medium text-ink-primary font-mono">
                      archive_invoice_legacy
                    </div>
                    <div className="mt-1 text-[11px] font-mono tabular-nums text-ink-muted">
                      billing-api · app/routes/invoices.py:34
                    </div>
                  </div>
                  <p className="text-xs text-ink-muted leading-relaxed">
                    Backend FastAPI routes with zero incoming <code className="font-mono">CALLS_API</code>{' '}
                    edges from any registered client repository are flagged automatically.
                  </p>
                </motion.div>
              )}

              {diagTab === 'dead' && (
                <motion.div
                  key="dead"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="space-y-3"
                >
                  <div className="py-3 px-3.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-mono text-ink-primary">
                        <RiBugLine className="w-3.5 h-3.5 text-ink-muted shrink-0" />
                        <span>_legacy_reconcile</span>
                      </div>
                      <Badge variant="navy" mono>
                        unreferenced
                      </Badge>
                    </div>
                    <div className="mt-1.5 text-[11px] font-mono tabular-nums text-ink-muted">
                      billing-api · app/services/billing_service.py:45–47
                    </div>
                  </div>
                  <p className="text-xs text-ink-muted leading-relaxed">
                    Internal non-route symbols with zero incoming <code className="font-mono">CALLS</code>{' '}
                    edges help teams prune stale migration helpers safely.
                  </p>
                </motion.div>
              )}

              {diagTab === 'cycles' && (
                <motion.div
                  key="cycles"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="space-y-3"
                >
                  <div className="py-3 px-3.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline border-l-2 border-l-bridge-400">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-mono text-bridge-300">
                        <RiLoopLeftLine className="w-3.5 h-3.5 text-bridge-400 shrink-0" />
                        <span>2-node Strongly Connected Component</span>
                      </div>
                      <Badge variant="amber" mono>
                        billing-api
                      </Badge>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] font-mono text-ink-secondary">
                      <span>billing_service.py</span>
                      <span className="text-bridge-400">⇄</span>
                      <span>tax_calculator.py</span>
                    </div>
                  </div>
                  <p className="text-xs text-ink-muted leading-relaxed">
                    Tarjan SCC detection surfaces circular module imports while recursive CTEs prevent
                    infinite cycles via path-array tracking.
                  </p>
                </motion.div>
              )}
            </AnimatePresence>

            <div className="mt-4 pt-3 border-t border-border-hairline flex items-center justify-between text-[11px] text-ink-muted font-mono">
              <span>Diagnostics refresh automatically on webhook sync</span>
              <span className="text-signal-300">Live</span>
            </div>
          </div>
        </div>

        {/* Right: AI Impact Brief Showcase */}
        <div className="lg:col-span-6 rounded-[var(--radius-md)] bg-surface-subtle border border-border-subtle flex flex-col overflow-hidden">
          <div className="px-5 py-4 border-b border-border-hairline bg-shell flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[13px] font-semibold text-ink-primary">
                AI Refactoring Impact Brief
              </h3>
              <p className="mt-0.5 text-xs text-ink-muted">
                POST /api/v1/ai/impact-brief · Subgraph serialized context
              </p>
            </div>
            <Badge
              variant="cobalt"
              mono
              icon={<RiSparkling2Fill className="w-3 h-3 text-cobalt-300" />}
            >
              impact-analyst
            </Badge>
          </div>

          <div className="p-5 flex-1 flex flex-col justify-between space-y-4">
            <div className="space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Badge variant="crimson">High Risk</Badge>
                  <span className="text-xs font-mono text-ink-secondary">
                    process_invoice_payment
                  </span>
                </div>
                <span className="text-[11px] font-mono text-ink-muted">
                  source_mode: <span className="text-cobalt-200">llm</span> (heuristic fallback)
                </span>
              </div>

              <div className="px-3 py-2 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline text-xs text-ink-secondary">
                <span className="text-ink-muted font-mono text-[10px] uppercase tracking-[0.06em] block mb-1">
                  Proposed Change
                </span>
                Require non-null <code className="font-mono text-ink-primary">idempotency_key</code>{' '}
                parameter on payment settlement before calling <code className="font-mono">charge_card</code>.
              </div>

              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <span className="text-ink-muted">Impacted repositories:</span>
                <Badge variant="signal" mono>
                  billing-api (3 symbols)
                </Badge>
                <Badge variant="cobalt" mono>
                  web-portal (2 callers)
                </Badge>
              </div>

              <div className="pt-2 border-t border-border-hairline space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                    Generated PR Migration Checklist
                  </span>
                  <button
                    id="copy-brief-checklist-btn"
                    type="button"
                    onClick={handleCopyChecklist}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
                  >
                    {copiedChecklist ? (
                      <>
                        <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                        <span className="text-signal-300">Copied markdown</span>
                      </>
                    ) : (
                      <>
                        <RiFileCopyLine className="w-3.5 h-3.5" />
                        <span>Copy markdown</span>
                      </>
                    )}
                  </button>
                </div>

                <ul className="space-y-1.5 text-xs text-ink-secondary">
                  <li className="flex items-start gap-2">
                    <RiCheckLine className="w-3.5 h-3.5 text-signal-400 shrink-0 mt-0.5" />
                    <span>
                      Deploy optional <code className="font-mono text-ink-primary">idempotency_key</code>{' '}
                      default in <code className="font-mono">pay_invoice</code> first.
                    </span>
                  </li>
                  <li className="flex items-start gap-2">
                    <RiCheckLine className="w-3.5 h-3.5 text-signal-400 shrink-0 mt-0.5" />
                    <span>
                      Update <code className="font-mono text-ink-primary">web-portal:payInvoice</code>{' '}
                      across the <code className="font-mono text-bridge-300">CALLS_API</code> bridge.
                    </span>
                  </li>
                  <li className="flex items-start gap-2">
                    <RiCheckLine className="w-3.5 h-3.5 text-signal-400 shrink-0 mt-0.5" />
                    <span>
                      Verify <code className="font-mono text-ink-primary">InvoiceList</code> settle flow
                      before enforcing required validation.
                    </span>
                  </li>
                </ul>
              </div>
            </div>

            <div className="pt-3 border-t border-border-hairline flex items-center justify-between text-[11px] text-ink-muted font-mono">
              <span>Redis commit-SHA cached · Rate-limited</span>
              <span className="text-cobalt-200">Gemini / OpenAI / Heuristic</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
