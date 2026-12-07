import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { RiLoader4Line } from '@remixicon/react';

export type ButtonVariant =
  | 'primary'
  | 'cobalt'
  | 'cobalt-soft'
  | 'secondary'
  | 'outline'
  | 'ghost'
  | 'danger';

export type ButtonSize = 'xs' | 'sm' | 'md' | 'lg' | 'icon';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
  loading?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-signal-500 hover:bg-signal-400 active:bg-signal-600 text-navy-50 border border-signal-400/40 shadow-[var(--shadow-button)]',
  cobalt:
    'bg-cobalt-600/90 hover:bg-cobalt-500 active:bg-cobalt-800 text-navy-50 border border-cobalt-400/35 shadow-[var(--shadow-button)]',
  'cobalt-soft':
    'bg-cobalt-600/20 hover:bg-cobalt-600/30 active:bg-cobalt-600/35 text-cobalt-200 border border-cobalt-400/30',
  secondary:
    'bg-surface hover:bg-surface-raised active:bg-navy-700 text-ink-primary border border-border-subtle hover:border-border-strong',
  outline:
    'bg-transparent hover:bg-navy-50/[0.04] text-ink-secondary hover:text-ink-primary border border-border-subtle hover:border-border-strong',
  ghost:
    'bg-transparent hover:bg-navy-50/[0.05] text-ink-secondary hover:text-ink-primary border border-transparent',
  danger:
    'bg-crimson-500/12 hover:bg-crimson-500/20 text-crimson-300 hover:text-navy-50 border border-crimson-500/25 hover:border-crimson-400/40',
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  xs: 'h-7 px-2.5 text-[11px] gap-1.5 rounded-[var(--radius-sm)]',
  sm: 'h-8 px-3 text-xs gap-1.5 rounded-[var(--radius-sm)]',
  md: 'h-9 px-3.5 text-[13px] gap-2 rounded-[var(--radius-sm)]',
  lg: 'h-10 px-4 text-sm gap-2 rounded-[var(--radius-md)]',
  icon: 'h-8 w-8 p-0 justify-center rounded-[var(--radius-sm)]',
};

export function Button({
  variant = 'primary',
  size = 'md',
  leadingIcon,
  trailingIcon,
  loading = false,
  disabled,
  className = '',
  children,
  type = 'button',
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center font-medium tracking-[-0.01em] transition-colors duration-150 cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70 focus-visible:ring-offset-2 focus-visible:ring-offset-canvas disabled:opacity-40 disabled:pointer-events-none ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...props}
    >
      {loading ? (
        <RiLoader4Line className="w-3.5 h-3.5 animate-spin shrink-0" />
      ) : (
        leadingIcon && <span className="shrink-0 inline-flex items-center">{leadingIcon}</span>
      )}
      {children}
      {!loading && trailingIcon && (
        <span className="shrink-0 inline-flex items-center">{trailingIcon}</span>
      )}
    </button>
  );
}
