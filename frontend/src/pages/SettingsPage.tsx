import { useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, LEVEL_ACTIONS, LEVEL_GESTURES, type Settings } from '../api';
import { Button, Notice, Panel } from '../ui';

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

    if (!form) return error ? <Notice tone="error">{error}</Notice> : <p className="text-soft">Loading settings</p>;

    return (
        <form
            className="max-w-2xl space-y-5"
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
            <Panel title="Media gestures" note="What each gesture does in Media mode">
                <div className="divide-line border-line divide-y border-t">
                    {Object.entries(GESTURES).map(([key, g]) => (
                        <label key={key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 last:pb-0">
                            <span className="min-w-0 flex-1 basis-48">
                                <span className="font-medium">{g.label}</span>
                                <span className="text-soft block text-sm">{g.how}</span>
                            </span>
                            <select
                                className="field text-sm"
                                value={form.mappings[key] ?? 'none'}
                                onChange={(e) => change({ mappings: { ...form.mappings, [key]: e.target.value } })}
                            >
                                {['none', 'volume', 'brightness', 'mute_toggle']
                                    .filter((a) => !LEVEL_ACTIONS.includes(a) || key in LEVEL_GESTURES)
                                    .map((a) => (
                                        <option key={a} value={a}>
                                            {ACTIONS[a]}
                                        </option>
                                    ))}
                            </select>
                        </label>
                    ))}
                </div>
            </Panel>
            <Panel title="Recognition">
                <label className="block">
                    <span className="flex justify-between font-medium">
                        Minimum confidence
                        <span className="tabular-nums">{Math.round(form.recognition_threshold * 100)}%</span>
                    </span>
                    <span className="text-soft block text-sm">
                        How sure the app must be that it sees a hand. Lower it if your hand is often missed.
                    </span>
                    <input
                        type="range"
                        min={0.5}
                        max={0.95}
                        step={0.05}
                        className="accent-accent mt-3 w-full"
                        value={form.recognition_threshold}
                        onChange={(e) => change({ recognition_threshold: Number(e.target.value) })}
                    />
                </label>
                <label className="border-line mt-4 flex items-center justify-between gap-4 border-t pt-4">
                    <span>
                        <span className="font-medium">Camera number</span>
                        <span className="text-soft block text-sm">
                            0 is usually the built-in camera. Restart the camera after changing it.
                        </span>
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
            </Panel>
            <div className="flex flex-wrap items-center gap-4">
                <Button type="submit" kind="primary">
                    Save settings
                </Button>
                <span role="status" className="text-accent text-sm font-medium">
                    {message}
                </span>
            </div>
            {error && <Notice tone="error">{error}</Notice>}
        </form>
    );
}
