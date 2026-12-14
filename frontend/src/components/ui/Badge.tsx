import type { HTMLAttributes, ReactNode } from 'react';

export type BadgeVariant =
  | 'signal'
  | 'cobalt'
  | 'cobalt-solid'
  | 'navy'
  | 'amber'
  | 'crimson'
  | 'crimson-solid'
  | 'azure'
  | 'outline';

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  icon?: ReactNode;
  mono?: boolean;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  signal: 'bg-signal-500/12 text-signal-300 border border-signal-400/25',
  cobalt: 'bg-cobalt-600/20 text-cobalt-200 border border-cobalt-400/25',
  'cobalt-solid': 'bg-cobalt-600/85 text-navy-50 border border-cobalt-400/35',
  navy: 'bg-navy-50/[0.05] text-ink-secondary border border-border-hairline',
  amber: 'bg-bridge-500/12 text-bridge-300 border border-bridge-400/25',
  crimson: 'bg-crimson-500/12 text-crimson-300 border border-crimson-400/25',
  'crimson-solid': 'bg-crimson-500/85 text-navy-50 border border-crimson-400/45',
  azure: 'bg-azure-500/12 text-azure-300 border border-azure-400/25',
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
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[5px] text-[11px] font-medium leading-tight whitespace-nowrap ${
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
  ready: 'bg-signal-400',
  indexing: 'bg-bridge-400 animate-pulse',
  failed: 'bg-crimson-400',
  idle: 'bg-ink-subtle',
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
        className={`w-1.5 h-1.5 rounded-full shrink-0 ${STATUS_DOT_CLASSES[state]}`}
        aria-hidden="true"
      />
      {label && <span className="text-xs text-ink-secondary">{label}</span>}
    </span>
  );
}
