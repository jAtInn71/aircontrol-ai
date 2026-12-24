import { useCallback, useEffect, useRef, useState } from 'react';
import { call, speak, useMode, useSignedText, type Live } from '../api';
import { Button, Camera, Notice, Panel } from '../ui';

const SUGGESTED = [
    'hello', 'thank you', 'please', 'sorry', 'yes', 'no', 'help', 'good morning', 'I', 'you', 'my', 'name',
    'want', 'need', 'not', 'go', 'eat', 'drink', 'water', 'food', 'home', 'toilet', 'hospital', 'doctor',
    'happy', 'sad', 'sick', 'hungry', 'tired', 'what', 'where', 'how'
];
const MIN_EXAMPLES = 3;
const PAUSE = 3000;

type WordList = { examples: Record<string, number>; accuracy: Record<string, number>; confused: [string, string][] };

const show = (w: string) => (w === 'i' ? 'I' : w);
const title = (w: string) => w.charAt(0).toUpperCase() + w.slice(1);

export default function WordsTab({ live }: { live: Live | null }) {
    const [list, setList] = useState<WordList | null>(null);
    const [said, setSaid] = useState<string[]>([]);
    const [sentence, setSentence] = useState('');
    const [text, setText] = useSignedText();
    const [guess, setGuess] = useState<{ id: number; words: string[] } | null>(null);
    const [auto, setAuto] = useState(() => localStorage.getItem('sign-auto') === 'yes');
    const [typedWord, setTypedWord] = useState('');
    const [newWord, setNewWord] = useState('');
    const [error, setError] = useState('');
    const [copied, setCopied] = useState(false);
    const lastId = useRef<number | null>(null);

    const running = live?.status === 'running';
    const words = live?.words;
    const teaching = words?.teaching ?? null;
    const signing = words?.signing ?? false;
    const signed = words?.signed;
    const fail = (e: Error) => setError(e.message);

    const load = useCallback(() => call<WordList>('/words').then(setList).catch(fail), []);
    // Refresh when a word is taught, example by example.
    useEffect(() => {
        load();
    }, [load, teaching?.word, teaching?.count]);

    useMode(live?.mode, 'words');

    useEffect(() => {
        if (!signed) return;
        const previous = lastId.current;
        lastId.current = signed.id;
        if (previous === null || previous === signed.id) return;
        if (signed.word) {
            const word = signed.word;
            setSaid((s) => [...s, word]);
            setGuess(null);
        } else setGuess({ id: signed.id, words: signed.guesses });
    }, [signed?.id]);

    useEffect(() => {
        if (!said.length) return setSentence('');
        let current = true;
        call<{ text: string }>('/sentence', 'POST', { words: said })
            .then((r) => current && setSentence(r.text))
            .catch(fail);
        return () => {
            current = false;
        };
    }, [said]);

    const finish = useCallback(
        (aloud: boolean) => {
            if (!sentence) return;
            setText((t) => (t.trim() ? `${t.trimEnd()} ${sentence}` : sentence));
            if (aloud) speak(sentence);
            setSaid([]);
            setGuess(null);
            setCopied(false);
        },
        [sentence, setText]
    );

    useEffect(() => {
        if (!auto || !sentence || signing || guess || teaching) return;
        const timer = setTimeout(() => finish(true), PAUSE);
        return () => clearTimeout(timer);
    }, [auto, sentence, signing, guess, teaching, finish]);

    const teach = (word: string) => {
        setError('');
        setGuess(null);
        scrollTo(0, 0); // the instructions are on the camera picture
        call('/words/teach', 'POST', { word }).catch(fail);
    };

    const pick = (word: string) => {
        if (!guess) return;
        setSaid((s) => [...s, word]);
        setGuess(null);
        call<WordList>('/words/confirm', 'POST', { id: guess.id, word }).then(setList).catch(fail);
    };

    const taught = Object.keys(list?.examples ?? {});
    const ready = taught.filter((w) => list!.examples[w] >= MIN_EXAMPLES);
    const suggestions = SUGGESTED.filter((w) => !taught.includes(w.toLowerCase()));

    let status = 'Raise your hands and sign one word';
    if (words?.too_long) status = 'That was very long. Lower your hands and try again';
    else if (signing) status = 'Watching. Lower your hands when the word is finished';
    else if (words && !words.face) status = 'Keep your face in the picture';
    else if (teaching) status = 'Sign it, then lower your hands out of the picture';
    else if (!ready.length) status = 'Teach your first word below';

    return (
        <>
            <div className="grid items-stretch gap-5 lg:grid-cols-2">
                <Camera live={live} error={error}>
                    <span className={`size-3 shrink-0 rounded-full ${signing ? 'bg-emerald-400' : 'bg-white/30'}`} />
                    <div role="status" className="min-w-0 flex-1">
                        {teaching && (
                            <p className="text-xl font-semibold">
                                {title(teaching.word)}{' '}
                                <span className="text-sm font-normal text-white/70 tabular-nums">
                                    {teaching.count} of {teaching.target} recorded
                                </span>
                            </p>
                        )}
                        <p className="text-sm">{status}</p>
                    </div>
                    {teaching && (
                        <button
                            type="button"
                            className="cursor-pointer rounded-lg bg-white/15 px-4 py-2 text-sm font-medium hover:bg-white/25"
                            onClick={() => call('/words/teach/stop', 'POST').catch(fail)}
                        >
                            Stop teaching
                        </button>
                    )}
                </Camera>

                <Panel className="flex flex-col">
                    <h2 className="text-soft text-sm font-medium">Current sentence</h2>
                    <p className={`mt-1 min-h-9 text-2xl tracking-tight ${sentence ? 'font-semibold' : 'text-soft'}`} aria-live="polite">
                        {sentence || 'Sign a word to begin'}
                    </p>
                    {said.length > 0 && (
                        <ul className="mt-3 flex flex-wrap gap-2" aria-label="Signed words">
                            {said.map((w, i) => (
                                <li key={i}>
                                    <button
                                        type="button"
                                        className="bg-raised hover:bg-stop-soft hover:text-stop-ink cursor-pointer rounded-md px-2.5 py-1 text-sm"
                                        aria-label={`Remove ${w}`}
                                        onClick={() => setSaid(said.filter((_, k) => k !== i))}
                                    >
                                        {show(w)} <span aria-hidden>×</span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                    {guess && (
                        <Notice tone="warn" className="mt-3">
                            {guess.words.length ? 'Not sure about that sign. Did you mean:' : 'That sign is not known yet. Teach it below.'}
                            <div className="text-ink mt-2 flex flex-wrap gap-2">
                                {guess.words.map((w) => (
                                    <Button key={w} onClick={() => pick(w)}>
                                        {title(w)}
                                    </Button>
                                ))}
                                <Button kind="quiet" onClick={() => setGuess(null)}>
                                    {guess.words.length ? 'None of these' : 'Close'}
                                </Button>
                            </div>
                        </Notice>
                    )}
                    <div className="mt-4 flex flex-wrap gap-2">
                        <Button kind="primary" disabled={!sentence} onClick={() => finish(true)}>
                            Finish and speak
                        </Button>
                        <Button disabled={!sentence} onClick={() => finish(false)}>
                            Finish
                        </Button>
                    </div>
                    <label className="mt-3 flex items-center gap-3 text-sm">
                        <input
                            type="checkbox"
                            className="accent-accent size-4"
                            checked={auto}
                            onChange={(e) => {
                                localStorage.setItem('sign-auto', e.target.checked ? 'yes' : 'no');
                                setAuto(e.target.checked);
                            }}
                        />
                        Finish and speak by itself after a 3 second pause
                    </label>
                    <form
                        className="mt-4 flex gap-2"
                        onSubmit={(e) => {
                            e.preventDefault();
                            if (typedWord.trim()) setSaid([...said, typedWord.trim()]);
                            setTypedWord('');
                        }}
                    >
                        <input
                            className="field min-w-0 flex-1 text-sm"
                            aria-label="Add a name or word by typing"
                            placeholder="Add a name or word by typing"
                            value={typedWord}
                            maxLength={40}
                            onChange={(e) => setTypedWord(e.target.value)}
                        />
                        <Button type="submit">Add</Button>
                    </form>

                    <div className="border-line mt-5 flex flex-1 flex-col border-t pt-4">
                        <label htmlFor="signed-text" className="text-soft text-sm font-medium">
                            Conversation
                        </label>
                        <textarea
                            id="signed-text"
                            className="field mt-2 min-h-24 w-full flex-1"
                            value={text}
                            placeholder="Finished sentences are collected here"
                            onChange={(e) => {
                                setCopied(false);
                                setText(e.target.value);
                            }}
                        />
                        <div className="mt-2 flex flex-wrap gap-2">
                            <Button disabled={!text.trim()} onClick={() => speak(text)}>
                                Speak all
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
                            <Button kind="quiet" disabled={!text} onClick={() => setText('')}>
                                Clear
                            </Button>
                        </div>
                    </div>
                </Panel>
            </div>

            <Panel
                title="Teach a word"
                note="Choose a word, sign it 5 times and lower your hands out of the picture after each one. Any sign language works, with one or two hands. Learn the correct signs from a Deaf signer or a trusted dictionary first."
            >
                <form
                    className="flex max-w-md gap-2"
                    onSubmit={(e) => {
                        e.preventDefault();
                        if (newWord.trim()) teach(newWord);
                        setNewWord('');
                    }}
                >
                    <input
                        className="field min-w-0 flex-1 text-sm"
                        aria-label="Word or short phrase to teach"
                        placeholder="Any word or short phrase"
                        maxLength={40}
                        value={newWord}
                        onChange={(e) => setNewWord(e.target.value)}
                    />
                    <Button type="submit" kind="primary" disabled={!running || !!teaching || !newWord.trim()}>
                        Teach
                    </Button>
                </form>
                {!running && <p className="text-soft mt-3 text-sm">Start the camera to teach a word.</p>}
                <div className="mt-3 flex flex-wrap gap-2">
                    {suggestions.map((w) => (
                        <Button key={w} disabled={!running || !!teaching} onClick={() => teach(w)}>
                            {title(w)}
                        </Button>
                    ))}
                </div>
            </Panel>

            {taught.length > 0 && (
                <Panel title="Words it knows" note={`${ready.length} of ${taught.length} ready to use`}>
                    {!!list?.confused.length && (
                        <Notice tone="warn" className="mb-4">
                            Easy to mix up: {list.confused.map(([a, b]) => `${title(a)} with ${title(b)}`).join(', ')}. Add more
                            examples of these words.
                        </Notice>
                    )}
                    <ul className="border-line divide-line divide-y border-t text-sm">
                        {taught.map((w) => (
                            <li key={w} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 last:pb-0">
                                <span className="min-w-28 flex-1 font-medium">{title(w)}</span>
                                <span className="text-soft tabular-nums">
                                    {list!.examples[w]} {list!.examples[w] === 1 ? 'example' : 'examples'}
                                </span>
                                <span
                                    className={`w-32 text-right tabular-nums ${(list!.accuracy[w] ?? 1) < 0.8 ? 'text-stop-ink font-semibold' : ''}`}
                                >
                                    {w in list!.accuracy ? `${Math.round(list!.accuracy[w] * 100)}% recognised` : 'Needs 3 examples'}
                                </span>
                                <span className="flex gap-1">
                                    <Button disabled={!running || !!teaching} onClick={() => teach(w)}>
                                        Add examples
                                    </Button>
                                    <Button
                                        kind="delete"
                                        disabled={!!teaching}
                                        onClick={() =>
                                            confirm(`Delete "${w}"? Its examples will be deleted.`) &&
                                            call<WordList>('/words/forget', 'POST', { word: w }).then(setList).catch(fail)
                                        }
                                    >
                                        Delete
                                    </Button>
                                </span>
                            </li>
                        ))}
                    </ul>
                </Panel>
            )}
        </>
    );
}
