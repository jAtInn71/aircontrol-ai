import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import { call, type Live } from '../api';

// Left, top, width and height of each drawing in public/sign-chart.jpg (612 x 612).
const CHART: Record<string, [number, number, number, number]> = {
    A: [23, 43, 63, 80], B: [116, 14, 55, 109], C: [208, 23, 62, 100], D: [295, 13, 58, 110],
    E: [377, 37, 62, 86], F: [466, 14, 58, 109], G: [531, 17, 59, 106], H: [20, 153, 69, 117],
    I: [123, 161, 55, 109], J: [213, 164, 75, 106], K: [332, 152, 56, 118], L: [437, 162, 78, 108],
    M: [540, 185, 51, 73], N: [31, 330, 51, 72], O: [107, 318, 61, 85], P: [174, 325, 83, 77],
    Q: [276, 325, 70, 77], R: [368, 287, 57, 115], S: [448, 325, 58, 77], T: [533, 320, 57, 82],
    U: [27, 448, 58, 118], V: [128, 449, 58, 117], W: [230, 448, 57, 118], X: [333, 465, 57, 101],
    Y: [414, 466, 86, 100], Z: [534, 451, 57, 115]
};
const LETTERS = Object.keys(CHART);
const EXTRA: Record<string, string> = {
    SPACE: 'Any shape you like that is not a letter, for example an open hand with spread fingers.',
    DELETE: 'Another free shape, for example a thumb pointing down.'
};
const TIPS: Record<string, string> = {
    F: 'Touch thumb and index finger, other three fingers up. This is the usual F and is easier to tell from B.',
    I: 'Hold it still. J uses this shape too.',
    M: 'Three fingers pointing down, as in the picture.',
    N: 'Two fingers pointing down, as in the picture.',
    S: 'Fist with the thumb across the front.',
    T: 'Thumb between index and middle finger.',
    Z: 'Hold the shape still while teaching. Draw the zigzag only when spelling.'
};
const TEACHABLE = [...LETTERS.filter((l) => l !== 'J'), ...Object.keys(EXTRA)];
const COUNTDOWN = 3;

type Signs = { takes: Record<string, number>; accuracy: Record<string, number>; confused: [string, string][] };
type Phase = { sign: string; left: number; seconds: number } | null;

const name = (s: string) => (s === 'SPACE' ? 'Space' : s === 'DELETE' ? 'Delete' : s);
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

function Picture({ sign, size }: { sign: string; size: number }) {
    const at = CHART[sign];
    if (!at)
        return (
            <span className="text-soft grid place-items-center text-2xl" style={{ width: size, height: size }} aria-hidden>
                {sign === 'SPACE' ? '␣' : '⌫'}
            </span>
        );
    const [x, y, width, height] = at;
    const zoom = size / 120;
    const crop: CSSProperties = {
        width: width * zoom,
        height: height * zoom,
        backgroundImage: 'url(/sign-chart.jpg)',
        backgroundSize: 612 * zoom,
        backgroundPosition: `${-x * zoom}px ${-y * zoom}px`
    };
    return (
        <span
            role="img"
            aria-label={`Hand shape for ${sign}`}
            className="grid place-items-center rounded bg-white"
            style={{ width: size, height: size }}
        >
            <span style={crop} />
        </span>
    );
}

export default function SignPage({ live }: { live: Live | null }) {
    const [signs, setSigns] = useState<Signs | null>(null);
    const [phase, setPhase] = useState<Phase>(null);
    const [error, setError] = useState('');
    const [text, setText] = useState(() => sessionStorage.getItem('sign-text') ?? '');
    const [picked, setPicked] = useState<string | null>(null);
    const [copied, setCopied] = useState(false);
    const run = useRef(0);
    const box = useRef<HTMLTextAreaElement>(null);
    const lastId = useRef<number | null>(null);

    const running = live?.status === 'running';
    const mode = live?.mode;
    const control = live?.control_enabled ?? false;
    const fail = (e: Error) => setError(e.message);

    useEffect(() => {
        call<Signs>('/signs').then(setSigns).catch(fail);
        return () => {
            run.current++;
        };
    }, []);

    useEffect(() => {
        if (mode && mode !== 'sign') call('/mode', 'POST', { mode: 'sign' }).catch(fail);
    }, [mode]);

    useEffect(() => sessionStorage.setItem('sign-text', text), [text]);

    const add = useCallback((sign: string) => {
        setCopied(false);
        setText((t) => (sign === 'DELETE' ? t.slice(0, -1) : t + (sign === 'SPACE' ? ' ' : sign)));
    }, []);

    const typed = live?.sign?.typed;
    useEffect(() => {
        if (!typed) return;
        const previous = lastId.current;
        lastId.current = typed.id;
        if (previous === null || typed.id === previous || !typed.sign) return;
        // With control on, the engine already types into the focused text box.
        if (control && document.hasFocus() && document.activeElement === box.current) return;
        add(typed.sign);
    }, [typed?.id]);

    const teach = async (list: string[]) => {
        const id = ++run.current;
        const cancelled = () => run.current !== id;
        setError('');
        try {
            for (const [i, sign] of list.entries()) {
                setPicked(sign);
                for (let seconds = COUNTDOWN; seconds > 0; seconds--) {
                    setPhase({ sign, left: list.length - i, seconds });
                    await wait(1000);
                    if (cancelled()) return;
                }
                setPhase({ sign, left: list.length - i, seconds: 0 });
                const result = await call<Signs>(`/signs/${sign}`, 'POST');
                setSigns(result);
                if (cancelled()) return;
            }
        } catch (e) {
            if (cancelled()) return;
            fail(e as Error);
        }
        setPhase(null);
    };

    const stopTeaching = () => {
        run.current++;
        setPhase(null);
    };

    const known = (s: string) => !!signs?.takes[s === 'J' ? 'I' : s];
    const missing = TEACHABLE.filter((s) => !known(s));
    const learned = LETTERS.filter(known).length;
    const sign = live?.sign;

    const status = !running
        ? ''
        : sign?.letter === 'Z' && !sign.waiting
          ? 'Now draw the zigzag'
          : sign?.waiting
            ? 'Added. Change your hand for the next letter'
            : sign?.letter
              ? 'Hold still'
              : sign?.unsure
                ? `Not sure: ${sign.unsure}`
                : live?.hands
                  ? 'No letter recognised'
                  : 'Show your hand';

    return (
        <div className="space-y-8">
            <div className="grid gap-6 lg:grid-cols-2">
                <section>
                    <div className="relative grid aspect-[4/3] place-items-center overflow-hidden rounded-lg bg-[#101713] text-white">
                        {running ? (
                            <img src="/api/stream" alt="Live camera with hand tracking" className="size-full object-contain" />
                        ) : (
                            <p className="px-6 text-center text-white/80">
                                {live?.status === 'starting' ? 'Starting the camera.' : 'Start the camera to use signs.'}
                            </p>
                        )}
                        {running && (
                            <div className="absolute inset-x-0 bottom-0 flex items-center gap-4 bg-black/75 px-4 py-3">
                                {phase ? (
                                    <>
                                        <Picture sign={phase.sign} size={88} />
                                        <div role="status" className="flex-1">
                                            <p className="text-2xl font-semibold">{name(phase.sign)}</p>
                                            <p className="text-sm">
                                                {phase.seconds ? 'Get ready' : 'Recording: tilt and move your hand a little'}
                                            </p>
                                        </div>
                                        <p className="text-3xl font-semibold tabular-nums">{phase.seconds || '●'}</p>
                                    </>
                                ) : (
                                    <>
                                        <p className="min-w-14 text-4xl font-semibold">{sign?.letter ? name(sign.letter) : '–'}</p>
                                        <div className="flex-1">
                                            <p>{learned ? status : 'Teach the first letters below'}</p>
                                            <div className="mt-2 h-2 overflow-hidden rounded-full bg-white/25">
                                                <div className="h-full bg-emerald-400" style={{ width: `${(sign?.progress ?? 0) * 100}%` }} />
                                            </div>
                                        </div>
                                    </>
                                )}
                            </div>
                        )}
                    </div>
                    <div className="mt-4 flex flex-wrap gap-3">
                        {running ? (
                            <button className="btn bg-stop text-white" onClick={() => (stopTeaching(), call('/camera/stop', 'POST').catch(fail))}>
                                Stop everything
                            </button>
                        ) : (
                            <button
                                className="btn bg-accent text-white"
                                disabled={!live || live.status === 'starting'}
                                onClick={() => (setError(''), call('/camera/start', 'POST').catch(fail))}
                            >
                                Start camera
                            </button>
                        )}
                    </div>
                    {(error || live?.error) && (
                        <p role="alert" className="text-stop mt-3 rounded-md bg-red-50 px-4 py-3">
                            {error || live?.error}
                        </p>
                    )}
                </section>

                <section className="flex flex-col">
                    <label htmlFor="sign-text" className="text-xl font-semibold">
                        Your text
                    </label>
                    <textarea
                        id="sign-text"
                        ref={box}
                        className="field mt-2 min-h-44 flex-1 text-2xl"
                        value={text}
                        placeholder="Letters you sign appear here"
                        onChange={(e) => (setCopied(false), setText(e.target.value))}
                    />
                    <div className="mt-3 flex flex-wrap gap-2">
                        <button className="btn border-line bg-panel border" onClick={() => add('SPACE')}>
                            Space
                        </button>
                        <button className="btn border-line bg-panel border" onClick={() => add('DELETE')} disabled={!text}>
                            Delete letter
                        </button>
                        <button className="btn border-line bg-panel border" onClick={() => setText('')} disabled={!text}>
                            Clear
                        </button>
                        <button
                            className="btn border-line bg-panel border"
                            disabled={!text}
                            onClick={() =>
                                navigator.clipboard.writeText(text).then(
                                    () => setCopied(true),
                                    () => setError('The browser did not allow copying. Select the text and copy it yourself.')
                                )
                            }
                        >
                            {copied ? 'Copied' : 'Copy'}
                        </button>
                        <button
                            className="btn bg-accent text-white"
                            disabled={!text.trim()}
                            onClick={() => {
                                speechSynthesis.cancel();
                                // Lower case, otherwise some voices spell capitals letter by letter.
                                speechSynthesis.speak(new SpeechSynthesisUtterance(text.toLowerCase()));
                            }}
                        >
                            Speak
                        </button>
                    </div>
                    <label className="border-line mt-5 flex items-start gap-3 border-t pt-4">
                        <input
                            type="checkbox"
                            className="accent-accent mt-1 size-4"
                            checked={control}
                            disabled={!running || !!phase}
                            onChange={(e) => {
                                setError('');
                                call('/control', 'POST', { enabled: e.target.checked }).catch(fail);
                            }}
                        />
                        <span>
                            Type into other apps too
                            <span className="text-soft block text-sm">
                                Letters go to the app you click on, such as Notes. Keep this page open in its own window.
                            </span>
                        </span>
                    </label>
                </section>
            </div>

            <section>
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                        <h2 className="text-xl font-semibold">Teach the letters</h2>
                        <p className="text-soft">
                            {learned} of {LETTERS.length} letters ready. Use the same hand for teaching and spelling.
                        </p>
                    </div>
                    {phase ? (
                        <button className="btn border-line bg-panel border" onClick={stopTeaching}>
                            Pause ({phase.left} left)
                        </button>
                    ) : (
                        missing.length > 0 && (
                            <button className="btn bg-accent text-white" disabled={!running} onClick={() => teach(missing)}>
                                Teach {missing.length} remaining
                            </button>
                        )
                    )}
                </div>

                {!!signs?.confused.length && (
                    <p className="mt-3 rounded-md bg-amber-100 px-4 py-3 text-amber-950">
                        Easy to mix up: {signs.confused.map(([a, b]) => `${name(a)} with ${name(b)}`).join(', ')}. Record these
                        again and make the difference clear.
                    </p>
                )}

                <ul className="mt-4 grid grid-cols-[repeat(auto-fill,minmax(6.5rem,1fr))] gap-3">
                    {[...LETTERS, ...Object.keys(EXTRA)].map((s) => (
                        <li key={s}>
                            <button
                                aria-pressed={picked === s}
                                onClick={() => setPicked(s)}
                                className="border-line bg-panel aria-pressed:border-accent flex w-full cursor-pointer flex-col items-center rounded-lg border-2 p-2"
                            >
                                <Picture sign={s} size={76} />
                                <span className="mt-1 font-semibold">{name(s)}</span>
                                <span className={`text-sm tabular-nums ${known(s) ? 'text-accent' : 'text-soft'}`}>
                                    {!known(s) ? 'Not taught' : s === 'J' ? 'Ready' : `${Math.round((signs!.accuracy[s] ?? 0) * 100)}%`}
                                </span>
                            </button>
                        </li>
                    ))}
                </ul>

                {picked && (
                    <div className="border-line mt-4 flex flex-wrap items-center gap-3 border-t pt-4">
                        <p className="min-w-0 flex-1 basis-64">
                            <strong>{name(picked)}: </strong>
                            {picked === 'J'
                                ? 'No recording needed. Make the I shape, then draw a hook: down and to the side with your little finger.'
                                : (EXTRA[picked] ?? TIPS[picked] ?? 'Copy the picture.')}
                        </p>
                        {picked !== 'J' && (
                            <>
                                <button className="btn bg-accent text-white" disabled={!running || !!phase} onClick={() => teach([picked])}>
                                    {known(picked) ? 'Record once more' : 'Record'}
                                </button>
                                {known(picked) && (
                                    <button
                                        className="btn text-stop"
                                        disabled={!!phase}
                                        onClick={() =>
                                            confirm(`Forget ${name(picked)}? Its recordings will be deleted.`) &&
                                            call<Signs>(`/signs/${picked}`, 'DELETE').then(setSigns).catch(fail)
                                        }
                                    >
                                        Forget
                                    </button>
                                )}
                            </>
                        )}
                    </div>
                )}
            </section>
        </div>
    );
}
