import { useEffect, useState } from 'react';
import { call, useLive } from './api';
import ActivityPage from './pages/ActivityPage';
import CalibratePage from './pages/CalibratePage';
import LivePage from './pages/LivePage';
import SettingsPage from './pages/SettingsPage';
import SignPage from './pages/SignPage';

const PAGES = { live: 'Live', sign: 'Sign', calibrate: 'Calibrate', activity: 'Activity', settings: 'Settings' } as const;
type Page = keyof typeof PAGES;

const fromHash = (): Page => {
    const name = location.hash.slice(1);
    return name in PAGES ? (name as Page) : 'live';
};

export default function App() {
    const live = useLive();
    const [page, setPage] = useState<Page>(fromHash);
    const [database, setDatabase] = useState(true);

    useEffect(() => {
        const update = () => setPage(fromHash());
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

    return (
        <div className="mx-auto max-w-6xl px-5 pb-12">
            <header className="border-line flex flex-wrap items-center justify-between gap-x-8 gap-y-2 border-b py-4">
                <h1 className="text-lg font-semibold">AirControl AI</h1>
                <nav className="flex gap-1">
                    {Object.entries(PAGES).map(([key, label]) => (
                        <a
                            key={key}
                            href={`#${key}`}
                            aria-current={page === key ? 'page' : undefined}
                            className="text-soft hover:text-ink aria-[current=page]:bg-ink rounded-md px-3 py-1.5 aria-[current=page]:text-white"
                        >
                            {label}
                        </a>
                    ))}
                </nav>
            </header>
            {!connected && (
                <p role="status" className="mt-5 rounded-md bg-amber-100 px-4 py-3 text-amber-950">
                    Connecting to the AirControl engine. If this stays here, run ./start.sh in the project folder.
                </p>
            )}
            {connected && !database && (
                <p role="alert" className="mt-5 rounded-md bg-amber-100 px-4 py-3 text-amber-950">
                    The database is not running, so settings and activity are not saved. Open Docker, then run: docker
                    compose up -d
                </p>
            )}
            <main className="mt-6">
                {page === 'live' && <LivePage live={live} />}
                {page === 'sign' && <SignPage live={live} />}
                {page === 'calibrate' && <CalibratePage live={live} />}
                {page === 'activity' && <ActivityPage />}
                {page === 'settings' && <SettingsPage />}
            </main>
        </div>
    );
}
