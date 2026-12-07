import type { HTMLAttributes, ReactNode } from 'react';

export type BadgeVariant =
  | 'signal'
  | 'cobalt'
  | 'cobalt-solid'
  | 'navy'
  | 'amber'
  | 'crimson'
  | 'azure'
  | 'outline';

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  icon?: ReactNode;
  mono?: boolean;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  signal: 'bg-signal-900/90 text-signal-300 border border-signal-500/40',
  cobalt: 'bg-cobalt-900/90 text-cobalt-200 border border-cobalt-400/40',
  'cobalt-solid': 'bg-cobalt-600 text-navy-50 border border-cobalt-400/50',
  navy: 'bg-navy-900 text-ink-secondary border border-border-subtle',
  amber: 'bg-bridge-900 text-bridge-300 border border-bridge-500/40',
  crimson: 'bg-crimson-900 text-crimson-300 border border-crimson-500/40',
  azure: 'bg-azure-900 text-azure-300 border border-azure-500/40',
  outline: 'bg-transparent text-ink-muted border border-border-subtle',
};

export function Badge({
  variant = 'navy',
  icon,
  mono = false,
  className = '',
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[var(--radius-sm)] text-[11px] font-semibold leading-tight tracking-[0.01em] whitespace-nowrap ${
        mono ? 'font-mono tabular-nums' : ''
      } ${BADGE_CLASSES[variant]} ${className}`}
      {...props}
    >
      {icon && <span className="shrink-0 inline-flex items-center">{icon}</span>}
      {children}
    </span>
  );
}

export type StatusDotState = 'ready' | 'indexing' | 'failed' | 'idle';

const STATUS_DOT_CLASSES: Record<StatusDotState, string> = {
  ready: 'bg-signal-400 ring-2 ring-signal-500/30',
  indexing: 'bg-bridge-400 ring-2 ring-bridge-400/30 animate-pulse',
  failed: 'bg-crimson-400 ring-2 ring-crimson-500/30',
  idle: 'bg-navy-400 ring-2 ring-navy-500/25',
};

export function StatusDot({
  state,
  label,
}: {
  state: StatusDotState;
  label?: string;
}) {
  return (
    <span className="inline-flex items-center gap-2">
      <span
        className={`w-2 h-2 rounded-full shrink-0 ${STATUS_DOT_CLASSES[state]}`}
        aria-hidden="true"
      />
      {label && <span className="text-xs font-medium text-ink-secondary">{label}</span>}
    </span>
  );
}
