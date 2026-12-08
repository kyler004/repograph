import type {
  InputHTMLAttributes,
  ReactNode,
  Ref,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react';
import {
  RiCheckboxCircleFill,
  RiCloseCircleFill,
  RiErrorWarningFill,
  RiInformationFill,
  RiSearchLine,
} from '@remixicon/react';

export function Kbd({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={`inline-flex items-center justify-center px-1.5 py-0.5 rounded-[var(--radius-xs)] bg-navy-50/[0.05] border border-border-subtle font-mono text-[10px] font-medium text-ink-muted leading-none ${className}`}
    >
      {children}
    </kbd>
  );
}

export function FieldLabel({
  htmlFor,
  children,
  optional = false,
  trailing,
}: {
  htmlFor?: string;
  children: ReactNode;
  optional?: boolean;
  trailing?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-2 mb-1.5">
      <label
        htmlFor={htmlFor}
        className="text-xs font-medium text-ink-secondary"
      >
        {children}
        {optional && <span className="ml-1.5 font-normal text-ink-muted">optional</span>}
      </label>
      {trailing}
    </div>
  );
}

export function FieldMessage({
  tone = 'hint',
  children,
}: {
  tone?: 'hint' | 'error' | 'success';
  children: ReactNode;
}) {
  const styles = {
    hint: 'text-ink-muted',
    error: 'text-crimson-300',
    success: 'text-signal-300',
  }[tone];

  const icon =
    tone === 'error' ? (
      <RiErrorWarningFill className="w-3.5 h-3.5 shrink-0 text-crimson-400" />
    ) : tone === 'success' ? (
      <RiCheckboxCircleFill className="w-3.5 h-3.5 shrink-0 text-signal-400" />
    ) : (
      <RiInformationFill className="w-3.5 h-3.5 shrink-0 text-ink-muted" />
    );

  return (
    <p className={`mt-1.5 flex items-center gap-1.5 text-[11px] leading-snug ${styles}`}>
      {icon}
      <span>{children}</span>
    </p>
  );
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  state?: 'default' | 'error' | 'success';
  leadingIcon?: ReactNode;
  trailingSlot?: ReactNode;
  mono?: boolean;
  inputRef?: Ref<HTMLInputElement>;
}

const STATE_BORDER: Record<NonNullable<InputProps['state']>, string> = {
  default:
    'border-border-subtle hover:border-border-strong focus-within:border-cobalt-400/80 focus-within:ring-2 focus-within:ring-cobalt-400/20',
  error:
    'border-crimson-500/50 focus-within:border-crimson-400 focus-within:ring-2 focus-within:ring-crimson-500/20',
  success:
    'border-signal-500/50 focus-within:border-signal-400 focus-within:ring-2 focus-within:ring-signal-500/20',
};

export function Input({
  state = 'default',
  leadingIcon,
  trailingSlot,
  mono = false,
  inputRef,
  className = '',
  ...props
}: InputProps) {
  return (
    <div
      className={`flex items-center gap-2 h-9 px-3 rounded-[var(--radius-sm)] bg-canvas border transition-colors ${STATE_BORDER[state]} ${className}`}
    >
      {leadingIcon && <span className="text-ink-muted shrink-0 inline-flex">{leadingIcon}</span>}
      <input
        ref={inputRef}
        className={`w-full bg-transparent text-[13px] text-ink-primary placeholder:text-ink-subtle focus:outline-none ${
          mono ? 'font-mono text-xs' : ''
        }`}
        {...props}
      />
      {trailingSlot && <span className="shrink-0 inline-flex items-center">{trailingSlot}</span>}
    </div>
  );
}

export interface SearchInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  onClear?: () => void;
  shortcut?: string;
  inputRef?: Ref<HTMLInputElement>;
}

export function SearchInput({
  value,
  onClear,
  shortcut,
  inputRef,
  className = '',
  ...props
}: SearchInputProps) {
  const hasValue = typeof value === 'string' && value.length > 0;
  return (
    <Input
      type="text"
      value={value}
      inputRef={inputRef}
      leadingIcon={<RiSearchLine className="w-3.5 h-3.5 text-ink-muted" />}
      trailingSlot={
        hasValue && onClear ? (
          <button
            type="button"
            onClick={onClear}
            aria-label="Clear search"
            className="text-ink-muted hover:text-ink-primary transition-colors cursor-pointer"
          >
            <RiCloseCircleFill className="w-4 h-4" />
          </button>
        ) : shortcut ? (
          <Kbd>{shortcut}</Kbd>
        ) : null
      }
      className={className}
      {...props}
    />
  );
}

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  state?: 'default' | 'error' | 'success';
}

export function Textarea({ state = 'default', className = '', ...props }: TextareaProps) {
  return (
    <textarea
      className={`w-full px-3 py-2 rounded-[var(--radius-sm)] bg-canvas border text-[13px] text-ink-primary placeholder:text-ink-subtle focus:outline-none resize-none transition-colors ${STATE_BORDER[state]} ${className}`}
      {...props}
    />
  );
}

export function Select({ className = '', children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`h-9 px-3 rounded-[var(--radius-sm)] bg-canvas border border-border-subtle hover:border-border-strong focus:border-cobalt-400/80 focus:ring-2 focus:ring-cobalt-400/20 focus:outline-none text-[13px] text-ink-primary transition-colors cursor-pointer ${className}`}
      {...props}
    >
      {children}
    </select>
  );
}
