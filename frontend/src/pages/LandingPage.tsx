import { motion } from 'motion/react';
import {
  RiArrowRightLine,
  RiArrowRightUpLine,
  RiGithubLine,
  RiTerminalBoxLine,
} from '@remixicon/react';
import { BlastRadiusPlayground } from '../components/landing/BlastRadiusPlayground';
import { DiagnosticsAiSection } from '../components/landing/DiagnosticsAiSection';
import { LandingFooter } from '../components/landing/LandingFooter';
import { LandingNavbar } from '../components/landing/LandingNavbar';
import { PipelineSection } from '../components/landing/PipelineSection';
import { QuickstartSecuritySection } from '../components/landing/QuickstartSecuritySection';
import { Button, StatusDot } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { navigate } from '../utils/navigation';

const TELEMETRY_BENCHMARKS = [
  {
    metric: '< 50ms',
    label: '6-hop traversal',
    detail: 'Recursive CTEs at 25k nodes / 100k edges',
    tone: 'text-signal-300',
  },
  {
    metric: '3-Pass',
    label: 'Deterministic engine',
    detail: 'Tree-sitter AST + blob_sha + CALLS_API stitch',
    tone: 'text-ink-primary',
  },
  {
    metric: 'Py · TS · JS',
    label: 'Polyglot parsing',
    detail: 'FastAPI, Flask, Express, React & axios/fetch',
    tone: 'text-bridge-300',
  },
  {
    metric: '1 Command',
    label: 'Self-hosted stack',
    detail: 'Postgres 16, Redis 7, Celery, API & UI',
    tone: 'text-cobalt-200',
  },
];

const REVEAL_VIEWPORT = { once: true, amount: 0.15 } as const;
const REVEAL_TRANSITION = { duration: 0.45, ease: [0.22, 1, 0.36, 1] } as const;

export function LandingPage() {
  const { user, setupRequired } = useAuth();

  const primaryHref = user ? '/app' : '/login';
  const primaryLabel = user
    ? 'Open Workspace'
    : setupRequired
    ? 'Initialize Workspace'
    : 'Launch Workspace';

  const scrollToQuickstart = () => {
    const el = document.getElementById('quickstart');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <div id="landing-page" className="min-h-screen w-full bg-canvas text-ink-primary flex flex-col">
      <LandingNavbar />

      <main className="flex-1">
        {/* Hero + Live Blast-Radius Playground */}
        <section className="relative overflow-hidden border-b border-border-hairline">
          <div
            className="absolute inset-x-0 top-0 h-[560px] rg-dot-grid opacity-80 pointer-events-none"
            aria-hidden="true"
            style={{
              maskImage: 'linear-gradient(to bottom, rgba(0,0,0,0.9) 25%, transparent 100%)',
              WebkitMaskImage:
                'linear-gradient(to bottom, rgba(0,0,0,0.9) 25%, transparent 100%)',
            }}
          />

          <div className="relative max-w-[1200px] mx-auto px-5 sm:px-8 pt-14 sm:pt-20 pb-16 sm:pb-20">
            {/* Editorial Top-Centered Hero Copy */}
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
              className="text-center"
            >
              <div className="inline-flex items-center gap-2.5 px-3 py-1 rounded-full bg-surface-subtle border border-border-subtle text-xs text-ink-secondary">
                <StatusDot state="ready" />
                <span className="font-mono text-[11px] tracking-[0.02em]">
                  Open-Source · Self-Hosted · v1.0
                </span>
              </div>

              <h1 className="mt-6 text-4xl sm:text-5xl lg:text-[56px] font-bold tracking-[-0.035em] leading-[1.06] text-ink-primary max-w-4xl mx-auto">
                See the cross-repo blast radius before you merge.
              </h1>

              <p className="mt-5 text-base sm:text-lg text-ink-secondary max-w-2xl mx-auto leading-relaxed">
                RepoGraph parses Python and TypeScript repositories with Tree-sitter, stitches
                frontend HTTP calls to backend routes automatically, and traces N-hop architectural
                impact in milliseconds.
              </p>

              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Button
                  id="hero-launch-workspace-btn"
                  variant="primary"
                  size="lg"
                  trailingIcon={<RiArrowRightLine className="w-4 h-4" />}
                  onClick={() => navigate(primaryHref)}
                >
                  {primaryLabel}
                </Button>

                <Button
                  id="hero-self-host-btn"
                  variant="outline"
                  size="lg"
                  leadingIcon={<RiTerminalBoxLine className="w-4 h-4" />}
                  onClick={scrollToQuickstart}
                >
                  Self-Host with Docker
                </Button>

                <a
                  href="https://github.com/kyler004/repograph"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-[13px] font-medium text-ink-muted hover:text-ink-primary transition-colors"
                >
                  <RiGithubLine className="w-4 h-4" />
                  <span>View on GitHub</span>
                  <RiArrowRightUpLine className="w-3.5 h-3.5" />
                </a>
              </div>
            </motion.div>

            {/* Full-Frame Interactive Blast-Radius Playground */}
            <motion.div
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
              className="mt-12 sm:mt-14"
            >
              <BlastRadiusPlayground />
            </motion.div>
          </div>
        </section>

        {/* Telemetry Benchmark Strip */}
        <section className="border-b border-border-hairline bg-shell/40">
          <div className="max-w-[1200px] mx-auto px-5 sm:px-8">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-border-hairline">
              {TELEMETRY_BENCHMARKS.map((item, idx) => (
                <motion.div
                  key={item.label}
                  initial={{ opacity: 0, y: 12 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={REVEAL_VIEWPORT}
                  transition={{ ...REVEAL_TRANSITION, delay: idx * 0.05 }}
                  className="py-6 sm:px-6 first:sm:pl-0 last:sm:pr-0"
                >
                  <div
                    className={`text-2xl font-bold font-mono tabular-nums tracking-[-0.02em] ${item.tone}`}
                  >
                    {item.metric}
                  </div>
                  <div className="mt-1 text-xs font-semibold text-ink-primary">{item.label}</div>
                  <div className="mt-0.5 text-xs text-ink-muted">{item.detail}</div>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        {/* Narrative Sections */}
        <div className="max-w-[1200px] mx-auto px-5 sm:px-8 py-20 lg:py-28 space-y-24 lg:space-y-32">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={REVEAL_VIEWPORT}
            transition={REVEAL_TRANSITION}
          >
            <PipelineSection />
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 18 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={REVEAL_VIEWPORT}
            transition={REVEAL_TRANSITION}
          >
            <DiagnosticsAiSection />
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 18 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={REVEAL_VIEWPORT}
            transition={REVEAL_TRANSITION}
          >
            <QuickstartSecuritySection />
          </motion.div>
        </div>
      </main>

      <LandingFooter />
    </div>
  );
}
