import { useCallback, useEffect, useRef, useState } from 'react';
import { call, type Live } from '../api';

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
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <section>
                <div className="relative grid aspect-[4/3] place-items-center overflow-hidden rounded-lg bg-[#101713] text-white">
                    {running ? (
                        <img src="/api/stream" alt="Live camera with hand tracking" className="size-full object-contain" />
                    ) : (
                        <p className="px-6 text-center text-white/80">
                            {live?.status === 'starting' ? 'Starting the camera.' : 'Start the camera to calibrate.'}
                        </p>
                    )}
                    {phase && step && (
                        <div role="status" className="absolute inset-x-0 bottom-0 flex items-center gap-4 bg-black/75 px-5 py-4">
                            <div className="flex-1">
                                <p className="text-sm text-white/75">
                                    Step {phase.step} of {phase.total}
                                </p>
                                <p className="text-2xl font-semibold">{step.label}</p>
                                <p>{step.how}</p>
                            </div>
                            <p className="text-right text-3xl font-semibold tabular-nums">
                                {phase.seconds || <span className="text-xl">Recording, hold still</span>}
                            </p>
                        </div>
                    )}
                </div>

                <div aria-live="polite">
                    {error && <p className="text-stop mt-3 rounded-md bg-red-50 px-4 py-3">{error}</p>}
                    {message && <p className="mt-3 rounded-md bg-emerald-100 px-4 py-3 text-emerald-950">{message}</p>}
                </div>

                <div className="mt-4 flex flex-wrap gap-3">
                    {phase ? (
                        <button className="btn border-line bg-panel border" onClick={cancel}>
                            Cancel
                        </button>
                    ) : !running ? (
                        <button
                            className="btn bg-accent text-white"
                            disabled={!live || live.status === 'starting'}
                            onClick={() => {
                                setError('');
                                call('/camera/start', 'POST').catch((e: Error) => setError(e.message));
                            }}
                        >
                            Start camera
                        </button>
                    ) : (
                        <>
                            {redoNames.length > 0 && (
                                <button className="btn bg-accent text-white" onClick={() => start(redoNames.map((s) => s.key))}>
                                    Record again: {redoNames.map((s) => s.label).join(', ')}
                                </button>
                            )}
                            <button
                                className={`btn ${redoNames.length ? 'border-line bg-panel border' : 'bg-accent text-white'}`}
                                onClick={() => start(STEPS.map((s) => s.key))}
                            >
                                {redoNames.length ? 'Start over' : saved ? 'Calibrate again' : 'Start calibration'}
                            </button>
                        </>
                    )}
                </div>
                {live?.error && <p className="text-stop mt-3">{live.error}</p>}
            </section>

            <aside className="space-y-6">
                <div>
                    <h2 className="text-xl font-semibold">Teach the app your hand</h2>
                    <p className="text-soft mt-2">
                        Hold five hand shapes, about half a minute in total. Use the hand and the seat you normally use.
                        Only finger measurements are saved, never pictures.
                    </p>
                </div>
                {saved ? (
                    <div>
                        <h2 className="font-semibold">Recognised correctly</h2>
                        <table className="border-line mt-2 w-full border-y tabular-nums">
                            <thead className="text-soft text-sm">
                                <tr>
                                    <th className="py-2 text-left font-normal">Hand shape</th>
                                    <th className="text-right font-normal">Before</th>
                                    <th className="text-right font-normal">Now</th>
                                </tr>
                            </thead>
                            <tbody className="divide-line divide-y">
                                {STEPS.map((s) => (
                                    <tr key={s.key}>
                                        <td className="py-2">{s.label}</td>
                                        <td className="text-soft text-right">{percent(saved.before[s.key])}</td>
                                        <td className="text-right font-semibold">{percent(saved.after[s.key])}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        <p className="text-soft mt-2 text-sm">
                            Measured on the second half of your recording from {new Date(saved.at).toLocaleString()}.
                        </p>
                        <button className="text-stop mt-3 cursor-pointer underline" disabled={!!phase} onClick={reset}>
                            Use standard settings
                        </button>
                    </div>
                ) : (
                    <p className="text-soft">Not calibrated yet. The standard settings are in use.</p>
                )}
            </aside>
        </div>
    );
}
