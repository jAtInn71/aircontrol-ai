import { useCallback, useEffect, useState } from 'react';
import { ACTIONS, call, GESTURES, type Activity } from '../api';
import { Button, Notice, Panel } from '../ui';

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

    if (error) return <Notice tone="error">{error}</Notice>;
    if (!data) return <p className="text-soft">Loading activity</p>;
    if (!data.recent.length)
        return (
            <Panel title="No activity yet">
                <p className="text-soft text-sm">Start the camera on the Control page and make a gesture.</p>
            </Panel>
        );

    return (
        <div className="grid items-start gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]">
            <Panel title="Most used gestures">
                {!data.gesture_counts.length && <p className="text-soft text-sm">None yet</p>}
                <dl className="divide-line divide-y text-sm tabular-nums">
                    {data.gesture_counts.map((g) => (
                        <div key={g.name} className="flex justify-between py-2 first:pt-0 last:pb-0">
                            <dt>{label(g.name)}</dt>
                            <dd className="font-medium">{g.count}</dd>
                        </div>
                    ))}
                </dl>
            </Panel>
            <Panel
                title="Latest activity"
                note="The 50 most recent entries"
                actions={
                    <Button kind="delete" onClick={clear}>
                        Delete all
                    </Button>
                }
            >
                <table className="w-full text-sm">
                    <thead className="text-soft text-left">
                        <tr>
                            <th className="pb-2 font-normal">Type</th>
                            <th className="pb-2 font-normal">What</th>
                            <th className="pb-2 font-normal">Detail</th>
                            <th className="pb-2 text-right font-normal">Time</th>
                        </tr>
                    </thead>
                    <tbody className="divide-line border-line divide-y border-t">
                        {data.recent.map((r) => (
                            <tr key={r.id}>
                                <td className="text-soft py-2 pr-3">{r.kind === 'gesture' ? 'Gesture' : 'Action'}</td>
                                <td className="py-2 pr-3 font-medium">{label(r.name)}</td>
                                <td className="text-soft py-2 pr-3 tabular-nums">{r.detail}</td>
                                <td className="text-soft py-2 text-right tabular-nums">
                                    <time dateTime={r.at}>
                                        {new Date(r.at).toLocaleString(undefined, {
                                            day: 'numeric',
                                            month: 'short',
                                            hour: '2-digit',
                                            minute: '2-digit',
                                            second: '2-digit'
                                        })}
                                    </time>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </Panel>
        </div>
    );
}
