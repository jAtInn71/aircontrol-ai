import { useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, MOUSE_GESTURES, type Live } from '../api';

export default function LivePage({ live }: { live: Live | null }) {
    const [error, setError] = useState('');
    const [volume, setVolume] = useState<{ level: number | null; muted: boolean } | null>(null);
    const status = live?.status ?? 'stopped';
    const running = status === 'running';
    const active = running || status === 'starting';
    const actionAt = live?.last_action?.at;

    useEffect(() => {
        call<{ level: number | null; muted: boolean }>('/volume')
            .then(setVolume)
            .catch(() => setVolume(null));
    }, [actionAt, live === null]);

    // The Sign page has its own mode; coming back here returns to Media.
    const signMode = live?.mode === 'sign';
    useEffect(() => {
        if (signMode) call('/mode', 'POST', { mode: 'media' }).catch(() => {});
    }, [signMode]);

    const send = (path: string, body?: unknown) => {
        setError('');
        call(path, 'POST', body).catch((e: Error) => setError(e.message));
    };

    const mouse = live?.mode === 'mouse';
    const gestures = mouse ? MOUSE_GESTURES : GESTURES;
    const shown = live?.gesture ? gestures[live.gesture] : null;
    const problem = error || live?.error;

    return (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <section>
                <div role="group" aria-label="Mode" className="border-line bg-panel mb-4 inline-flex rounded-lg border p-1">
                    {(['media', 'mouse'] as const).map((mode) => (
                        <button
                            key={mode}
                            disabled={!live}
                            aria-pressed={live?.mode === mode}
                            className="aria-pressed:bg-ink text-soft cursor-pointer rounded-md px-4 py-1.5 font-medium aria-pressed:text-white"
                            onClick={() => live?.mode !== mode && send('/mode', { mode })}
                        >
                            {mode === 'media' ? 'Media' : 'Mouse'}
                        </button>
                    ))}
                </div>
                {running && (
                    <div
                        className={`mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-3 ${
                            live?.control_enabled ? 'bg-emerald-100 text-emerald-950' : 'bg-amber-100 text-amber-950'
                        }`}
                    >
                        <p role="status" className="min-w-0 flex-1 basis-56">
                            <strong className="block">Computer control is {live?.control_enabled ? 'ON' : 'OFF'}</strong>
                            {!live?.control_enabled
                                ? 'Practice only: gestures are recognised but change nothing.'
                                : mouse
                                  ? 'Your hand moves the mouse. Lower your hand to pause.'
                                  : 'Your gestures now do what you chose in Settings.'}
                        </p>
                        <button
                            className={`btn ${live?.control_enabled ? 'bg-panel text-ink' : 'bg-accent text-white'}`}
                            onClick={() => send('/control', { enabled: !live?.control_enabled })}
                        >
                            {live?.control_enabled ? 'Turn control off' : 'Turn control on'}
                        </button>
                    </div>
                )}
                <div className="grid aspect-[4/3] place-items-center overflow-hidden rounded-lg bg-[#101713] text-white">
                    {running ? (
                        <img src="/api/stream" alt="Live camera with hand tracking" className="size-full object-contain" />
                    ) : (
                        <p className="max-w-sm px-6 text-center text-white/80">
                            {status === 'starting'
                                ? 'Starting the camera. Your Mac may ask for permission.'
                                : 'The camera is off. The picture is processed on this computer and never saved.'}
                        </p>
                    )}
                </div>
                {problem && (
                    <p role="alert" className="text-stop mt-3 rounded-md bg-red-50 px-4 py-3">
                        {problem}
                    </p>
                )}
                <div className="mt-4 flex flex-wrap gap-3">
                    {active ? (
                        <button className="btn bg-stop text-white" onClick={() => send('/camera/stop')}>
                            Stop everything
                        </button>
                    ) : (
                        <button className="btn bg-accent text-white" disabled={!live} onClick={() => send('/camera/start')}>
                            Start camera
                        </button>
                    )}
                </div>
            </section>

            <aside className="space-y-6">
                <div>
                    <h2 className="text-soft text-sm">Gesture</h2>
                    <p className="text-3xl font-semibold">{shown?.label ?? 'None'}</p>
                    <p className="text-soft mt-1 text-sm tabular-nums">
                        {shown ? `${Math.round(live!.confidence * 100)}% confidence` : 'Show one hand to the camera'}
                    </p>
                </div>
                {!mouse && (
                    <div>
                        <h2 className="text-soft text-sm">Pinch distance</h2>
                        <div className="bg-line mt-2 h-2.5 overflow-hidden rounded-full">
                            <div className="bg-accent h-full" style={{ width: `${live?.pinch ?? 0}%` }} />
                        </div>
                    </div>
                )}
                <dl className="border-line divide-line divide-y border-y tabular-nums">
                    {[
                        ['Hands seen', live?.hands ?? 0],
                        ['Frames per second', live?.fps ?? 0],
                        [
                            'Computer volume',
                            volume?.level == null ? 'Not available' : `${volume.level}%${volume.muted ? ' (muted)' : ''}`
                        ],
                        [
                            'Last action',
                            live?.last_action
                                ? [ACTIONS[live.last_action.name], live.last_action.detail].filter(Boolean).join(': ')
                                : 'None yet'
                        ]
                    ].map(([name, value]) => (
                        <div key={name} className="flex justify-between gap-4 py-2.5">
                            <dt className="text-soft">{name}</dt>
                            <dd className="text-right">{value}</dd>
                        </div>
                    ))}
                </dl>
                <div>
                    <h2 className="font-semibold">Gestures to try</h2>
                    <ul className="mt-2 space-y-2 text-sm">
                        {Object.entries(gestures).map(([key, g]) => (
                            <li key={key}>
                                <span className="font-medium">{g.label}</span>
                                <span className="text-soft block">{g.how}</span>
                            </li>
                        ))}
                    </ul>
                </div>
            </aside>
        </div>
    );
}
