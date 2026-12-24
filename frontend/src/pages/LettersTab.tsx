import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import { call, speak, useMode, useSignedText, type Live } from '../api';
import { Button, Camera, Notice, Panel } from '../ui';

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
    D: 'Index finger straight up. The other fingertips touch your thumb.',
    F: 'Touch thumb and index finger, other three fingers up. This is the usual F and is easier to tell from B.',
    H: 'Index and middle fingers together, pointing sideways. U points straight up.',
    I: 'Hold it still. J uses this shape too.',
    M: 'Three fingers pointing down, as in the picture.',
    N: 'Two fingers pointing down, as in the picture.',
    Q: 'Thumb and index finger pointing down, with a clear gap between them.',
    R: 'Index and middle fingers clearly crossed, palm to the camera.',
    S: 'Fist with the thumb across the front.',
    T: 'Thumb between index and middle finger.',
    U: 'Index and middle fingers side by side, straight up.',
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

export default function LettersTab({ live }: { live: Live | null }) {
    const [signs, setSigns] = useState<Signs | null>(null);
    const [phase, setPhase] = useState<Phase>(null);
    const [error, setError] = useState('');
    const [text, setText] = useSignedText();
    const [picked, setPicked] = useState<string | null>(null);
    const [copied, setCopied] = useState(false);
    const run = useRef(0);
    const box = useRef<HTMLTextAreaElement>(null);
    const lastId = useRef<number | null>(null);

    const running = live?.status === 'running';
    const control = live?.control_enabled ?? false;
    const fail = (e: Error) => setError(e.message);

    useEffect(() => {
        call<Signs>('/signs').then(setSigns).catch(fail);
        return () => {
            run.current++;
        };
    }, []);

    useMode(live?.mode, 'sign');

    const add = useCallback((sign: string) => {
        setCopied(false);
        setText((t) => {
            if (sign === 'DELETE') return t.slice(0, -1);
            if (sign === 'SPACE') return t + ' ';
            // A capital only at the start of a sentence, like normal writing.
            return t + (/(^|[.?!])\s*$/.test(t) ? sign : sign.toLowerCase());
        });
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
        scrollTo(0, 0); // the countdown is on the camera picture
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

    // Stopping the camera also ends a countdown.
    useEffect(() => {
        if (!running) stopTeaching();
    }, [running]);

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
        <>
            <div className="grid items-stretch gap-5 lg:grid-cols-2">
                <Camera live={live} error={error}>
                    {phase ? (
                        <>
                            <Picture sign={phase.sign} size={84} />
                            <div role="status" className="flex-1">
                                <p className="text-2xl font-semibold">{name(phase.sign)}</p>
                                <p className="text-sm text-white/70">
                                    {phase.seconds ? 'Get ready' : 'Recording: tilt and move your hand a little'}
                                </p>
                            </div>
                            <p className="text-3xl font-semibold tabular-nums">
                                {phase.seconds || <span className="block size-4 rounded-full bg-red-500" />}
                            </p>
                        </>
                    ) : (
                        <>
                            <p className="min-w-12 text-center text-3xl font-semibold">{sign?.letter ? name(sign.letter) : '–'}</p>
                            <div className="flex-1">
                                <p className="text-sm">{!signs || learned ? status : 'Teach the first letters below'}</p>
                                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/20">
                                    <div className="h-full bg-emerald-400" style={{ width: `${(sign?.progress ?? 0) * 100}%` }} />
                                </div>
                            </div>
                        </>
                    )}
                </Camera>

                <Panel className="flex flex-col">
                    <label htmlFor="sign-text" className="font-semibold">
                        Your text
                    </label>
                    <textarea
                        id="sign-text"
                        ref={box}
                        className="field mt-3 min-h-40 flex-1 text-xl"
                        value={text}
                        placeholder="Letters you sign appear here"
                        onChange={(e) => {
                            setCopied(false);
                            setText(e.target.value);
                        }}
                    />
                    <div className="mt-3 flex flex-wrap gap-2">
                        <Button kind="primary" disabled={!text.trim()} onClick={() => speak(text)}>
                            Speak
                        </Button>
                        <Button
                            disabled={!text}
                            onClick={() =>
                                navigator.clipboard.writeText(text).then(
                                    () => setCopied(true),
                                    () => setError('The browser did not allow copying. Select the text and copy it yourself.')
                                )
                            }
                        >
                            {copied ? 'Copied' : 'Copy'}
                        </Button>
                        <Button onClick={() => add('SPACE')}>Space</Button>
                        <Button onClick={() => add('DELETE')} disabled={!text}>
                            Delete letter
                        </Button>
                        <Button kind="quiet" onClick={() => setText('')} disabled={!text}>
                            Clear
                        </Button>
                    </div>
                    <label className="border-line mt-4 flex items-start gap-3 border-t pt-4">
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
                        <span className="text-sm">
                            <span className="font-medium">Type into other apps too</span>
                            <span className="text-soft block">
                                Letters go to the app you click on, such as Notes. Keep this page open in its own window.
                            </span>
                        </span>
                    </label>
                </Panel>
            </div>

            <Panel
                title="Teach the letters"
                note={
                    signs
                        ? `${learned} of ${LETTERS.length} letters ready. Use the same hand for teaching and spelling.`
                        : 'Loading your letters'
                }
                actions={
                    phase ? (
                        <Button onClick={stopTeaching}>Pause ({phase.left} left)</Button>
                    ) : (
                        signs &&
                        missing.length > 0 && (
                            <Button kind="primary" disabled={!running} onClick={() => teach(missing)}>
                                Teach {missing.length} remaining
                            </Button>
                        )
                    )
                }
            >
                {!!signs?.confused.length && (
                    <Notice tone="warn" className="mb-4">
                        Easy to mix up: {signs.confused.map(([a, b]) => `${name(a)} with ${name(b)}`).join(', ')}. Record these
                        again and make the difference clear.
                    </Notice>
                )}

                <ul className="grid grid-cols-[repeat(auto-fill,minmax(5.75rem,1fr))] gap-2.5">
                    {[...LETTERS, ...Object.keys(EXTRA)].map((s) => {
                        const score = signs?.accuracy[s] ?? 0;
                        return (
                            <li key={s}>
                                <button
                                    type="button"
                                    aria-pressed={picked === s}
                                    onClick={() => setPicked(s)}
                                    className="border-line hover:border-soft aria-pressed:border-accent aria-pressed:ring-accent flex w-full cursor-pointer flex-col items-center rounded-lg border p-2 transition aria-pressed:ring-1"
                                >
                                    <Picture sign={s} size={68} />
                                    <span className="mt-1.5 font-semibold">{name(s)}</span>
                                    <span
                                        className={`text-xs tabular-nums ${known(s) && s !== 'J' && score < 0.8 ? 'text-stop-ink font-semibold' : 'text-soft'}`}
                                    >
                                        {!signs ? 'Loading' : !known(s) ? 'Not taught' : s === 'J' ? 'Ready' : `${Math.round(score * 100)}%`}
                                    </span>
                                </button>
                            </li>
                        );
                    })}
                </ul>

                {picked && (
                    <div className="border-line bg-panel sticky bottom-3 mt-4 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 shadow-lg">
                        <p className="min-w-0 flex-1 basis-64 text-sm">
                            <strong className="font-semibold">{name(picked)}. </strong>
                            {picked === 'J'
                                ? 'No recording needed. Make the I shape, then draw a hook: down and to the side with your little finger.'
                                : (EXTRA[picked] ?? TIPS[picked] ?? 'Copy the picture.')}
                            {picked !== 'J' && (
                                <span className="text-soft block">
                                    {signs?.takes[picked]
                                        ? `${signs.takes[picked]} ${signs.takes[picked] === 1 ? 'recording' : 'recordings'} saved`
                                        : signs
                                          ? 'No recording yet'
                                          : 'Loading'}
                                    {!running && '. Start the camera to record.'}
                                </span>
                            )}
                        </p>
                        {picked !== 'J' && (
                            <>
                                <Button kind="primary" disabled={!running || !!phase} onClick={() => teach([picked])}>
                                    {known(picked) ? 'Record once more' : 'Record'}
                                </Button>
                                {known(picked) && (
                                    <Button
                                        kind="delete"
                                        disabled={!!phase}
                                        onClick={() =>
                                            confirm(`Delete all recordings of ${name(picked)}? You can record it again afterwards.`) &&
                                            call<Signs>(`/signs/${picked}`, 'DELETE').then(setSigns).catch(fail)
                                        }
                                    >
                                        Delete recordings
                                    </Button>
                                )}
                            </>
                        )}
                    </div>
                )}
            </Panel>
        </>
    );
}
