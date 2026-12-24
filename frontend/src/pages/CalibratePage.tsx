import { useCallback, useEffect, useRef, useState } from 'react';
import { call, type Live } from '../api';
import { Button, Camera, Notice, Panel } from '../ui';

const STEPS = [
    { key: 'open_palm', label: 'Open palm', how: 'Straighten all five fingers and spread them a little.' },
    { key: 'fist', label: 'Fist', how: 'Fold all your fingers into your palm.' },
    { key: 'point', label: 'Point', how: 'Only your index finger up. Fold your thumb in.' },
    { key: 'pinch_closed', label: 'Closed pinch', how: 'Touch thumb and index fingertips. Fold the other three fingers.' },
    { key: 'pinch_open', label: 'Wide pinch', how: 'Spread thumb and index finger wide. Keep the other three folded.' }
];
const COUNTDOWN = 4;

type Scores = Record<string, number>;
type Saved = { before: Scores; after: Scores; at: string } | null;
type Result = { ok: true; changed: boolean } | { ok: false; message: string; redo: string[] };
type Phase = { step: number; total: number; key: string; seconds: number } | null;

const percent = (n: number) => `${Math.round(n * 100)}%`;
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

export default function CalibratePage({ live }: { live: Live | null }) {
    const [saved, setSaved] = useState<Saved>(null);
    const [phase, setPhase] = useState<Phase>(null);
    const [redo, setRedo] = useState<string[]>([]);
    const [message, setMessage] = useState('');
    const [error, setError] = useState('');
    const run = useRef(0);
    const running = live?.status === 'running';

    const load = useCallback(
        () =>
            call<{ saved: Saved }>('/calibration')
                .then((r) => setSaved(r.saved))
                .catch((e: Error) => setError(e.message)),
        []
    );
    useEffect(() => {
        load();
        return () => {
            run.current++; // leaving the page cancels the countdown
        };
    }, [load]);

    const start = async (keys: string[]) => {
        const id = ++run.current;
        const cancelled = () => run.current !== id;
        setError('');
        setMessage('');
        let remaining = keys;
        try {
            for (const [i, key] of keys.entries()) {
                for (let seconds = COUNTDOWN; seconds > 0; seconds--) {
                    setPhase({ step: i + 1, total: keys.length, key, seconds });
                    await wait(1000);
                    if (cancelled()) return;
                }
                setPhase({ step: i + 1, total: keys.length, key, seconds: 0 });
                await call(`/calibration/record/${key}`, 'POST');
                if (cancelled()) return;
                remaining = keys.slice(i + 1);
            }
            const result = await call<Result>('/calibration/finish', 'POST');
            if (cancelled()) return;
            if (result.ok) {
                setRedo([]);
                setMessage(
                    result.changed
                        ? 'Calibration saved. The app now uses your hand.'
                        : 'The standard settings already fit your hand better, so they stay in use.'
                );
                await load();
            } else {
                setRedo(result.redo);
                setError(result.message);
            }
        } catch (e) {
            if (cancelled()) return;
            setRedo(remaining);
            setError((e as Error).message);
        }
        setPhase(null);
    };

    const cancel = () => {
        run.current++;
        setPhase(null);
        setRedo([]);
    };

    // Stopping the camera also ends a countdown.
    useEffect(() => {
        if (!running) {
            run.current++;
            setPhase(null);
        }
    }, [running]);

    const reset = () => {
        if (!confirm('Go back to the standard settings? Your calibration will be deleted.')) return;
        call('/calibration', 'DELETE')
            .then(() => {
                setMessage('Standard settings are in use.');
                return load();
            })
            .catch((e: Error) => setError(e.message));
    };

    const step = phase && STEPS.find((s) => s.key === phase.key)!;
    const redoNames = STEPS.filter((s) => redo.includes(s.key));

    return (
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="space-y-4">
                <Camera live={live} error={error}>
                    {phase && step ? (
                        <>
                            <div role="status" className="flex-1">
                                <p className="text-sm text-white/70">
                                    Step {phase.step} of {phase.total}
                                </p>
                                <p className="text-2xl font-semibold">{step.label}</p>
                                <p className="text-sm">{step.how}</p>
                            </div>
                            <p className="text-right text-3xl font-semibold tabular-nums">
                                {phase.seconds || <span className="text-base">Hold still</span>}
                            </p>
                        </>
                    ) : (
                        <p className="text-sm text-white/70">Sit where you normally sit, with your whole hand in the picture.</p>
                    )}
                </Camera>
                {message && <Notice tone="ok">{message}</Notice>}
                {running && (
                    <div className="flex flex-wrap gap-2">
                        {phase ? (
                            <Button onClick={cancel}>Cancel</Button>
                        ) : (
                            <>
                                {redoNames.length > 0 && (
                                    <Button kind="primary" onClick={() => start(redoNames.map((s) => s.key))}>
                                        Record again: {redoNames.map((s) => s.label).join(', ')}
                                    </Button>
                                )}
                                <Button
                                    kind={redoNames.length ? 'secondary' : 'primary'}
                                    onClick={() => start(STEPS.map((s) => s.key))}
                                >
                                    {redoNames.length ? 'Start over' : saved ? 'Calibrate again' : 'Start calibration'}
                                </Button>
                            </>
                        )}
                    </div>
                )}
            </div>

            <div className="space-y-5">
                <Panel
                    title="Teach the app your hand"
                    note="Five hand shapes, about half a minute in total. Only finger measurements are saved, never pictures."
                >
                    <ol className="space-y-3 text-sm">
                        {STEPS.map((s) => (
                            <li key={s.key} className={phase?.key === s.key ? 'text-accent' : ''}>
                                <span className="font-medium">{s.label}</span>
                                <span className="text-soft block">{s.how}</span>
                            </li>
                        ))}
                    </ol>
                </Panel>
                <Panel title="Recognised correctly">
                    {saved ? (
                        <>
                            <table className="w-full text-sm tabular-nums">
                                <thead className="text-soft">
                                    <tr>
                                        <th className="pb-2 text-left font-normal">Hand shape</th>
                                        <th className="pb-2 text-right font-normal">Before</th>
                                        <th className="pb-2 text-right font-normal">Now</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-line border-line divide-y border-y">
                                    {STEPS.map((s) => (
                                        <tr key={s.key}>
                                            <td className="py-2">{s.label}</td>
                                            <td className="text-soft text-right">{percent(saved.before[s.key])}</td>
                                            <td className="text-right font-semibold">{percent(saved.after[s.key])}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                            <p className="text-soft mt-3 text-sm">
                                Measured on the second half of your recording from {new Date(saved.at).toLocaleString()}.
                            </p>
                            <Button kind="delete" className="mt-2 -ml-3.5" disabled={!!phase} onClick={reset}>
                                Use standard settings
                            </Button>
                        </>
                    ) : (
                        <p className="text-soft text-sm">Not calibrated yet. The standard settings are in use.</p>
                    )}
                </Panel>
            </div>
        </div>
    );
}
