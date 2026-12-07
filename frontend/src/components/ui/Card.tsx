import type { HTMLAttributes, ReactNode } from 'react';

export type CardVariant = 'surface' | 'shell' | 'canvas' | 'interactive';

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: CardVariant;
}

const CARD_VARIANTS: Record<CardVariant, string> = {
  surface:
    'bg-surface border border-border-subtle shadow-[var(--shadow-panel)]',
  shell: 'bg-shell border border-border-subtle',
  canvas: 'bg-canvas border border-navy-800',
  interactive:
    'bg-surface hover:bg-surface-raised border border-border-subtle hover:border-border-strong transition-colors duration-150 cursor-pointer shadow-[var(--shadow-panel)]',
};

export function Card({
  variant = 'surface',
  className = '',
  children,
  ...props
}: CardProps) {
  return (
    <div
      className={`rounded-[var(--radius-md)] ${CARD_VARIANTS[variant]} ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
  icon,
  className = '',
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`flex items-start justify-between gap-3 px-4 py-3.5 border-b border-border-subtle ${className}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        {icon && (
          <span className="mt-0.5 text-cobalt-300 shrink-0 inline-flex items-center">
            {icon}
          </span>
        )}
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-ink-primary tracking-[-0.015em] truncate">
            {title}
          </h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-ink-muted leading-relaxed">{subtitle}</p>
          )}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function MetricTile({
  label,
  value,
  tone = 'default',
  hint,
}: {
  label: string;
  value: string | number;
  tone?: 'default' | 'signal' | 'cobalt' | 'amber' | 'crimson';
  hint?: string;
}) {
  const valueTone: Record<typeof tone, string> = {
    default: 'text-ink-primary',
    signal: 'text-signal-300',
    cobalt: 'text-cobalt-200',
    amber: 'text-bridge-300',
    crimson: 'text-crimson-300',
  };

  return (
    <div className="px-3 py-2.5 rounded-[var(--radius-sm)] bg-shell border border-border-subtle">
      <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-muted">
        {label}
      </div>
      <div className={`mt-1 text-lg font-bold font-mono tabular-nums ${valueTone[tone]}`}>
        {value}
      </div>
      {hint && <div className="mt-0.5 text-[11px] text-ink-muted">{hint}</div>}
    </div>
  );
}
