import { useCallback, useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, type Activity } from '../api';

const label = (name: string) => GESTURES[name]?.label ?? ACTIONS[name] ?? name;

export default function ActivityPage() {
    const [data, setData] = useState<Activity | null>(null);
    const [error, setError] = useState('');

    const load = useCallback(() => {
        call<Activity>('/activity')
            .then((d) => {
                setData(d);
                setError('');
            })
            .catch((e: Error) => setError(e.message));
    }, []);

    useEffect(() => {
        load();
        const timer = setInterval(load, 3000);
        return () => clearInterval(timer);
    }, [load]);

    const clear = () => {
        if (confirm('Delete all saved activity? This cannot be undone.')) {
            call('/activity', 'DELETE')
                .then(load)
                .catch((e: Error) => setError(e.message));
        }
    };

    if (error) return <p role="alert" className="text-stop">{error}</p>;
    if (!data) return <p className="text-soft">Loading activity</p>;
    if (!data.recent.length)
        return <p className="text-soft">No activity yet. Start the camera on the Live page and make a gesture.</p>;

    return (
        <div className="grid gap-10 md:grid-cols-[16rem_minmax(0,1fr)]">
            <section>
                <h2 className="text-xl font-semibold">Most used gestures</h2>
                <dl className="border-line divide-line mt-3 divide-y border-y tabular-nums">
                    {!data.gesture_counts.length && <p className="text-soft py-2.5">None yet</p>}
                    {data.gesture_counts.map((g) => (
                        <div key={g.name} className="flex justify-between py-2.5">
                            <dt>{label(g.name)}</dt>
                            <dd>{g.count}</dd>
                        </div>
                    ))}
                </dl>
            </section>
            <section>
                <div className="flex items-center justify-between">
                    <h2 className="text-xl font-semibold">Latest activity</h2>
                    <button className="btn text-stop" onClick={clear}>
                        Delete all
                    </button>
                </div>
                <ul className="border-line divide-line mt-3 divide-y border-y">
                    {data.recent.map((r) => (
                        <li key={r.id} className="flex flex-wrap justify-between gap-x-4 py-2.5">
                            <span>
                                {r.kind === 'gesture' ? 'Saw' : 'Did'}: {label(r.name)}
                                {r.detail && <span className="text-soft"> ({r.detail})</span>}
                            </span>
                            <time dateTime={r.at} className="text-soft tabular-nums">
                                {new Date(r.at).toLocaleString()}
                            </time>
                        </li>
                    ))}
                </ul>
            </section>
        </div>
    );
}
