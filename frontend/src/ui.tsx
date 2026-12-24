import { useState, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { call, type Live } from './api';

const BUTTONS = {
    primary: 'bg-accent text-on-accent hover:brightness-110',
    secondary: 'border border-line bg-panel hover:bg-raised',
    danger: 'bg-stop text-white hover:brightness-110',
    quiet: 'text-soft hover:bg-raised hover:text-ink',
    delete: 'text-stop-ink hover:bg-stop-soft'
};

export function Button({
    kind = 'secondary',
    className = '',
    ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof BUTTONS }) {
    return (
        <button
            type="button"
            {...props}
            className={`inline-flex min-h-9 cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 py-1.5 text-sm font-medium transition disabled:pointer-events-none disabled:opacity-45 ${BUTTONS[kind]} ${className}`}
        />
    );
}

export function Panel({
    title,
    note,
    actions,
    children,
    className = ''
}: {
    title?: ReactNode;
    note?: ReactNode;
    actions?: ReactNode;
    children?: ReactNode;
    className?: string;
}) {
    return (
        <section className={`border-line bg-panel rounded-xl border p-5 ${className}`}>
            {(title || actions) && (
                <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 basis-56">
                        {title && <h2 className="text-base font-semibold">{title}</h2>}
                        {note && <p className="text-soft mt-0.5 max-w-[70ch] text-sm">{note}</p>}
                    </div>
                    {actions}
                </div>
            )}
            {children}
        </section>
    );
}

export function Segmented<T extends string>({
    label,
    options,
    value,
    onChange,
    disabled
}: {
    label: string;
    options: [T, string][];
    value: T | undefined;
    onChange: (value: T) => void;
    disabled?: boolean;
}) {
    return (
        <div role="group" aria-label={label} className="bg-raised inline-flex rounded-lg p-1">
            {options.map(([key, text]) => (
                <button
                    key={key}
                    type="button"
                    disabled={disabled}
                    aria-pressed={value === key}
                    onClick={() => value !== key && onChange(key)}
                    className="text-soft hover:text-ink aria-pressed:bg-panel aria-pressed:text-ink cursor-pointer rounded-md px-4 py-1.5 text-sm font-medium transition aria-pressed:shadow-sm"
                >
                    {text}
                </button>
            ))}
        </div>
    );
}

const TONES = {
    error: 'bg-stop-soft text-stop-ink',
    warn: 'bg-warn-soft text-warn-ink',
    ok: 'bg-ok-soft text-ok-ink'
};

export function Notice({
    tone,
    children,
    className = ''
}: {
    tone: keyof typeof TONES;
    children: ReactNode;
    className?: string;
}) {
    return (
        <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-lg px-4 py-3 text-sm ${TONES[tone]} ${className}`}>
            {children}
        </div>
    );
}

export function Meter({ value, label }: { value: number; label: string }) {
    return (
        <div
            role="progressbar"
            aria-label={label}
            aria-valuenow={Math.round(value)}
            aria-valuemin={0}
            aria-valuemax={100}
            className="bg-raised h-2 overflow-hidden rounded-full"
        >
            <div className="bg-accent h-full" style={{ width: `${value}%` }} />
        </div>
    );
}

/** The camera picture, with room for a status strip along the bottom edge. */
export function Camera({ live, children, error }: { live: Live | null; children?: ReactNode; error?: string }) {
    const [failed, setFailed] = useState('');
    const running = live?.status === 'running';
    const starting = live?.status === 'starting';
    const problem = error || failed || live?.error;
    return (
        <div>
            <div className="overflow-hidden rounded-xl bg-[#0b0e12] text-white">
                <div className="grid aspect-[4/3] place-items-center">
                    {running ? (
                        <img src="/api/stream" alt="Live camera with hand tracking" className="size-full object-contain" />
                    ) : (
                        <div className="max-w-xs px-6 text-center">
                            <p className="font-medium">{starting ? 'Starting the camera' : 'Camera is off'}</p>
                            <p className="mt-1 text-sm text-white/70">
                                {starting
                                    ? 'Your Mac may ask for permission.'
                                    : 'The picture is processed on this computer and never saved.'}
                            </p>
                            {!starting && (
                                <button
                                    type="button"
                                    disabled={!live}
                                    className="mt-4 cursor-pointer rounded-lg bg-white px-4 py-2 text-sm font-medium text-[#14181f] hover:bg-white/90 disabled:opacity-45"
                                    onClick={() => {
                                        setFailed('');
                                        call('/camera/start', 'POST').catch((e: Error) => setFailed(e.message));
                                    }}
                                >
                                    Start camera
                                </button>
                            )}
                        </div>
                    )}
                </div>
                {running && children && (
                    <div className="flex min-h-18 items-center gap-4 border-t border-white/10 px-4 py-3">{children}</div>
                )}
            </div>
            {problem && (
                <Notice tone="error" className="mt-3">
                    {problem}
                </Notice>
            )}
        </div>
    );
}

const PATHS = {
    live: 'M9 11V5.5a1.5 1.5 0 0 1 3 0V11m0-1V4.5a1.5 1.5 0 0 1 3 0V11m0-4.5a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-1a6 6 0 0 1-4.6-2.2L3.6 15a1.6 1.6 0 0 1 2.5-2L9 15.5V8',
    sign: 'M4 5h16v11H9l-5 4zM8 9h8M8 12.5h5',
    calibrate: 'M12 3v4M12 17v4M3 12h4M17 12h4M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z',
    activity: 'M4 20V10M10 20V4M16 20v-7M21 20H3',
    settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4'
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
    return (
        <svg
            viewBox="0 0 24 24"
            className="size-5 shrink-0"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden
        >
            <path d={PATHS[name]} />
        </svg>
    );
}
