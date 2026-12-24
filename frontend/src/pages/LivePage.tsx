import { useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, LEVEL_ACTIONS, LEVEL_GESTURES, MOUSE_GESTURES, useMode, type Live, type Settings } from '../api';
import { Camera, Meter, Panel, Segmented } from '../ui';

type Levels = { volume: number | null; muted: boolean; brightness: number | null };

export default function LivePage({ live }: { live: Live | null }) {
    const [error, setError] = useState('');
    const [levels, setLevels] = useState<Levels | null>(null);
    const [mappings, setMappings] = useState<Record<string, string>>({});
    const actionAt = live?.last_action?.at;

    useEffect(() => {
        if (live) call<Settings>('/settings').then((s) => setMappings(s.mappings)).catch(() => {});
    }, [live === null]);

    // Levels change many times a second while adjusting, so read them once it pauses.
    useEffect(() => {
        const timer = setTimeout(() => {
            call<Levels>('/levels').then(setLevels).catch(() => setLevels(null));
        }, 250);
        return () => clearTimeout(timer);
    }, [actionAt, live === null]);

    // The Sign page has its own modes; coming back here returns to Media.
    useMode(live?.mode, 'media', ['media', 'mouse']);

    const send = (path: string, body?: unknown) => {
        setError('');
        call(path, 'POST', body).catch((e: Error) => setError(e.message));
    };

    const mouse = live?.mode === 'mouse';
    const gestures = mouse ? MOUSE_GESTURES : GESTURES;
    const shown = live?.gesture ? gestures[live.gesture] : null;
    const control = live?.control_enabled ?? false;

    return (
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="space-y-4">
                    <Segmented
                        label="Mode"
                        options={[
                            ['media', 'Media'],
                            ['mouse', 'Mouse']
                        ]}
                        value={live?.mode}
                        disabled={!live}
                        onChange={(mode) => send('/mode', { mode })}
                    />
                <Camera live={live} error={error}>
                    <div className="min-w-0 flex-1" role="status">
                        <p className="flex items-center gap-2 font-medium">
                            <span className={`size-2 rounded-full ${control ? 'bg-emerald-400' : 'bg-amber-300'}`} />
                            Computer control is {control ? 'on' : 'off'}
                        </p>
                        <p className="text-sm text-white/70">
                            {!control
                                ? 'Practice only: gestures change nothing.'
                                : mouse
                                  ? 'Your hand moves the mouse. Lower your hand to pause.'
                                  : 'Your gestures do what you chose in Settings.'}
                        </p>
                    </div>
                    <button
                        type="button"
                        className={`cursor-pointer rounded-lg px-4 py-2 text-sm font-medium ${
                            control ? 'bg-white/15 hover:bg-white/25' : 'bg-emerald-400 text-emerald-950 hover:bg-emerald-300'
                        }`}
                        onClick={() => send('/control', { enabled: !control })}
                    >
                        {control ? 'Turn off' : 'Turn control on'}
                    </button>
                </Camera>
            </div>

            <div className="space-y-5">
                <Panel title="Recognised gesture">
                    <p className="text-3xl font-semibold tracking-tight">{shown?.label ?? 'None'}</p>
                    <p className="text-soft mt-1 text-sm tabular-nums">
                        {shown ? `${Math.round(live!.confidence * 100)}% confidence` : 'Show one hand to the camera'}
                    </p>
                    {!mouse && (
                        <div className="mt-4">
                            <p className="text-soft mb-1.5 flex justify-between text-sm tabular-nums">
                                Pinch distance <span>{live?.pinch ?? 0}%</span>
                            </p>
                            <Meter label="Pinch distance" value={live?.pinch ?? 0} />
                        </div>
                    )}
                    <dl className="border-line divide-line mt-4 divide-y border-t text-sm tabular-nums">
                        {[
                            ['Hands seen', live?.hands ?? 0],
                            [
                                'Computer volume',
                                levels?.volume == null ? 'Not available' : `${levels.volume}%${levels.muted ? ' (muted)' : ''}`
                            ],
                            ['Screen brightness', levels?.brightness == null ? 'Not available' : `${levels.brightness}%`],
                            [
                                'Last action',
                                live?.last_action
                                    ? [ACTIONS[live.last_action.name], live.last_action.detail].filter(Boolean).join(': ')
                                    : 'None yet'
                            ]
                        ].map(([name, value]) => (
                            <div key={name} className="flex justify-between gap-4 py-2 last:pb-0">
                                <dt className="text-soft">{name}</dt>
                                <dd className="text-right font-medium">{value}</dd>
                            </div>
                        ))}
                    </dl>
                </Panel>
                <Panel title={mouse ? 'Mouse gestures' : 'Media gestures'}>
                    <ul className="space-y-3 text-sm">
                        {Object.entries(gestures).map(([key, g]) => (
                            <li key={key} className={live?.gesture === key ? 'text-accent' : ''}>
                                <span className="flex justify-between gap-3 font-medium">
                                    {g.label}
                                    {!mouse && mappings[key] && mappings[key] !== 'none' && <span>{ACTIONS[mappings[key]]}</span>}
                                </span>
                                <span className="text-soft block">
                                    {g.how}
                                    {!mouse && LEVEL_ACTIONS.includes(mappings[key]) && `. ${LEVEL_GESTURES[key]}`}
                                </span>
                            </li>
                        ))}
                    </ul>
                </Panel>
            </div>
        </div>
    );
}
