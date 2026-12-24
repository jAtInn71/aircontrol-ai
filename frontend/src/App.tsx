import { useEffect, useState } from 'react';
import { call, useLive } from './api';
import ActivityPage from './pages/ActivityPage';
import CalibratePage from './pages/CalibratePage';
import LivePage from './pages/LivePage';
import SettingsPage from './pages/SettingsPage';
import SignPage from './pages/SignPage';
import { Button, Icon, Notice } from './ui';

const PAGES = {
    live: ['Control', 'Computer control'],
    sign: ['Sign', 'Sign language'],
    calibrate: ['Calibrate', 'Calibration'],
    activity: ['Activity', 'Activity'],
    settings: ['Settings', 'Settings']
} as const;
type Page = keyof typeof PAGES;

const fromHash = (): Page => {
    const name = location.hash.slice(1);
    return name in PAGES ? (name as Page) : 'live';
};

export default function App() {
    const live = useLive();
    const [page, setPage] = useState<Page>(fromHash);
    const [database, setDatabase] = useState(true);
    const [error, setError] = useState('');

    useEffect(() => {
        const update = () => {
            setPage(fromHash());
            setError('');
            scrollTo(0, 0);
        };
        addEventListener('hashchange', update);
        return () => removeEventListener('hashchange', update);
    }, []);

    const connected = live !== null;
    useEffect(() => {
        if (!connected) return;
        call<{ database: boolean }>('/health')
            .then((h) => setDatabase(h.database))
            .catch(() => {});
    }, [connected, page]);

    const on = live?.status === 'running' || live?.status === 'starting';

    return (
        <div className="min-h-screen md:grid md:grid-cols-[14rem_minmax(0,1fr)]">
            <aside className="border-line bg-panel border-b md:sticky md:top-0 md:h-screen md:border-r md:border-b-0">
                <p className="hidden px-5 pt-5 pb-6 text-[17px] font-semibold tracking-tight md:block">AirControl AI</p>
                <nav aria-label="Main" className="grid grid-cols-5 gap-1 p-2 md:block md:space-y-1 md:px-3 md:py-0">
                    {(Object.keys(PAGES) as Page[]).map((key) => (
                        <a
                            key={key}
                            href={`#${key}`}
                            aria-current={page === key ? 'page' : undefined}
                            className="text-soft hover:bg-raised hover:text-ink aria-[current=page]:bg-raised aria-[current=page]:text-ink flex flex-col items-center gap-1 rounded-lg py-2 text-xs font-medium transition md:flex-row md:gap-3 md:px-3 md:text-sm"
                        >
                            <Icon name={key} />
                            {PAGES[key][0]}
                        </a>
                    ))}
                </nav>
            </aside>

            <div className="min-w-0">
                <header className="border-line bg-ground sticky top-0 z-20 flex min-h-16 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b px-5 py-3 lg:px-8">
                    <h1 className="text-xl font-semibold tracking-tight">{PAGES[page][1]}</h1>
                    <div className="flex items-center gap-4">
                        <p className="text-soft flex items-center gap-2 text-sm tabular-nums">
                            <span
                                className={`size-2 rounded-full ${!connected ? 'bg-stop' : live.status === 'running' ? 'bg-accent' : 'bg-soft/50'}`}
                            />
                            {!connected
                                ? 'Not connected'
                                : live.status === 'running'
                                  ? `Camera on, ${live.fps} fps`
                                  : live.status === 'starting'
                                    ? 'Starting'
                                    : 'Camera off'}
                        </p>
                        {on && (
                            <Button
                                kind="danger"
                                onClick={() => {
                                    setError('');
                                    call('/camera/stop', 'POST').catch((e: Error) => setError(e.message));
                                }}
                            >
                                Stop everything
                            </Button>
                        )}
                    </div>
                </header>

                <main className="mx-auto max-w-6xl space-y-5 px-5 py-6 lg:px-8">
                    {!connected && (
                        <Notice tone="warn">
                            Connecting to the AirControl engine. If this stays here, run ./start.sh in the project folder.
                        </Notice>
                    )}
                    {connected && !database && (
                        <Notice tone="warn">
                            The database is not running, so nothing is saved. Open Docker, then run: docker compose up -d
                        </Notice>
                    )}
                    {error && <Notice tone="error">{error}</Notice>}
                    {page === 'live' && <LivePage live={live} />}
                    {page === 'sign' && <SignPage live={live} />}
                    {page === 'calibrate' && <CalibratePage live={live} />}
                    {page === 'activity' && <ActivityPage />}
                    {page === 'settings' && <SettingsPage />}
                </main>
            </div>
        </div>
    );
}
