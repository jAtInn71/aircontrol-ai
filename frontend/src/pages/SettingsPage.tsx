import { useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, type Settings } from '../api';

export default function SettingsPage() {
    const [form, setForm] = useState<Settings | null>(null);
    const [message, setMessage] = useState('');
    const [error, setError] = useState('');

    useEffect(() => {
        call<Settings>('/settings')
            .then(setForm)
            .catch((e: Error) => setError(e.message));
    }, []);

    const change = (patch: Partial<Settings>) => {
        setMessage('');
        setForm((f) => f && { ...f, ...patch });
    };

    if (!form) return <p className={error ? 'text-stop' : 'text-soft'}>{error || 'Loading settings'}</p>;

    return (
        <form
            className="max-w-xl space-y-8"
            onSubmit={(e) => {
                e.preventDefault();
                setError('');
                call<Settings>('/settings', 'PUT', form)
                    .then((s) => {
                        setForm(s);
                        setMessage('Settings saved');
                    })
                    .catch((err: Error) => setError(err.message));
            }}
        >
            <section>
                <h2 className="text-xl font-semibold">What each gesture does in Media mode</h2>
                <div className="border-line divide-line mt-3 divide-y border-y">
                    {Object.entries(GESTURES).map(([key, g]) => (
                        <label key={key} className="flex items-center justify-between gap-4 py-3">
                            {g.label}
                            <select
                                className="field"
                                value={form.mappings[key] ?? 'none'}
                                onChange={(e) => change({ mappings: { ...form.mappings, [key]: e.target.value } })}
                            >
                                {['none', 'volume', 'mute_toggle']
                                    .filter((a) => a !== 'volume' || key === 'pinch')
                                    .map((a) => (
                                        <option key={a} value={a}>
                                            {ACTIONS[a]}
                                        </option>
                                    ))}
                            </select>
                        </label>
                    ))}
                </div>
            </section>
            <section className="space-y-5">
                <h2 className="text-xl font-semibold">Recognition</h2>
                <label className="block">
                    <span className="flex justify-between">
                        Minimum confidence
                        <span className="tabular-nums">{Math.round(form.recognition_threshold * 100)}%</span>
                    </span>
                    <input
                        type="range"
                        min={0.5}
                        max={0.95}
                        step={0.05}
                        className="accent-accent mt-2 w-full"
                        value={form.recognition_threshold}
                        onChange={(e) => change({ recognition_threshold: Number(e.target.value) })}
                    />
                    <span className="text-soft text-sm">How sure the app must be that it sees a hand. Lower it if your hand is often missed.</span>
                </label>
                <label className="flex items-center justify-between gap-4">
                    <span>
                        Camera number
                        <span className="text-soft block text-sm">0 is usually the built-in camera. Restart the camera after changing it.</span>
                    </span>
                    <input
                        type="number"
                        min={0}
                        max={9}
                        required
                        className="field w-20"
                        value={form.camera_index}
                        onChange={(e) => change({ camera_index: Number(e.target.value) })}
                    />
                </label>
            </section>
            <div className="flex items-center gap-4">
                <button className="btn bg-accent text-white">Save settings</button>
                <span role="status" className="text-accent">
                    {message}
                </span>
                {error && (
                    <span role="alert" className="text-stop">
                        {error}
                    </span>
                )}
            </div>
        </form>
    );
}
