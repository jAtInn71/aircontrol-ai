import { useEffect, useRef, useState } from 'react';

export type Live = {
    mode: 'media' | 'mouse' | 'sign' | 'words';
    status: 'stopped' | 'starting' | 'running' | 'error';
    error: string | null;
    fps: number;
    hands: number;
    gesture: string | null;
    confidence: number;
    pinch: number | null;
    control_enabled: boolean;
    sign: {
        letter: string | null;
        unsure: string | null;
        progress: number;
        waiting: boolean;
        typed: { id: number; sign: string | null };
    } | null;
    words: LiveWords | null;
    last_action: { name: string; detail: string; at: number } | null;
};

export type LiveWords = {
    signing: boolean;
    too_long: boolean;
    face: boolean;
    teaching: { word: string; count: number; target: number } | null;
    signed: { id: number; word: string | null; guesses: string[] };
};

export type Settings = {
    camera_index: number;
    recognition_threshold: number;
    mappings: Record<string, string>;
};

export type Activity = {
    recent: { id: number; kind: string; name: string; detail: string; at: string }[];
    gesture_counts: { name: string; count: number }[];
};

export const GESTURES: Record<string, { label: string; how: string }> = {
    pinch: { label: 'Pinch', how: 'Thumb and index finger out, other fingers folded' },
    fist: { label: 'Fist', how: 'All fingers folded' },
    open_palm: { label: 'Open palm', how: 'All fingers straight' },
    point: { label: 'Point', how: 'Only the index finger up, thumb folded in' },
    two_fingers: { label: 'Two fingers', how: 'Index and middle fingers up' }
};

export const MOUSE_GESTURES: Record<string, { label: string; how: string }> = {
    move: { label: 'Move', how: 'Only the index finger up, then move your hand' },
    click: { label: 'Click', how: 'Touch thumb and index finger, then let go. Do it twice to double-click' },
    drag: { label: 'Drag', how: 'Keep thumb and index finger together and move your hand' },
    right_click: { label: 'Right-click', how: 'Touch thumb and middle finger' },
    scroll: { label: 'Scroll', how: 'Index and middle fingers up, then raise or lower your hand. Further is faster' }
};

/** Gestures that can say "how much", and how they do it. */
export const LEVEL_GESTURES: Record<string, string> = {
    pinch: 'Open your fingers for more, close them for less',
    two_fingers: 'Raise your hand for more, lower it for less'
};
export const LEVEL_ACTIONS = ['volume', 'brightness'];

export const ACTIONS: Record<string, string> = {
    none: 'Do nothing',
    volume: 'Change volume',
    brightness: 'Change brightness',
    mute_toggle: 'Mute or unmute',
    click: 'Click',
    double_click: 'Double-click',
    right_click: 'Right-click',
    drag: 'Drag',
    scroll: 'Scroll'
};

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
    let res: Response;
    try {
        res = await fetch(`/api${path}`, {
            method,
            headers: body ? { 'Content-Type': 'application/json' } : undefined,
            body: body ? JSON.stringify(body) : undefined
        });
    } catch {
        throw new Error('The AirControl engine is not reachable.');
    }
    if (!res.ok) {
        const detail = (await res.json().catch(() => null))?.detail;
        throw new Error(typeof detail === 'string' ? detail : 'The AirControl engine did not respond properly.');
    }
    return res.json();
}

/** Signed text is shared by the Letters and Words tabs and kept until the browser tab closes. */
export function useSignedText() {
    const [text, setText] = useState(() => sessionStorage.getItem('sign-text') ?? '');
    useEffect(() => sessionStorage.setItem('sign-text', text), [text]);
    return [text, setText] as const;
}

/**
 * Keeps the engine in the mode this page needs. After the first time only the focused window
 * may switch, otherwise two open tabs would keep changing the mode back and forth.
 */
export function useMode(current: Live['mode'] | undefined, wanted: Live['mode'], accepted = [wanted]) {
    const opened = useRef(false);
    const [focused, setFocused] = useState(0);
    useEffect(() => {
        const update = () => setFocused((n) => n + 1);
        addEventListener('focus', update);
        return () => removeEventListener('focus', update);
    }, []);
    useEffect(() => {
        if (!current) return;
        const maySwitch = !opened.current || document.hasFocus();
        opened.current = true;
        if (maySwitch && !accepted.includes(current)) call('/mode', 'POST', { mode: wanted }).catch(() => {});
    }, [current, focused]);
}

export function speak(text: string) {
    speechSynthesis.cancel();
    // Lower case, otherwise some voices spell capitals letter by letter.
    speechSynthesis.speak(new SpeechSynthesisUtterance(text.toLowerCase()));
}

/** Live engine state; null while the engine is unreachable. */
export function useLive(): Live | null {
    const [live, setLive] = useState<Live | null>(null);
    useEffect(() => {
        let socket: WebSocket;
        let retry: ReturnType<typeof setTimeout>;
        let closed = false;
        const connect = () => {
            socket = new WebSocket(`ws://${location.host}/ws`);
            socket.onmessage = (e) => !closed && setLive(JSON.parse(e.data));
            socket.onclose = () => {
                if (closed) return;
                setLive(null);
                retry = setTimeout(connect, 1500);
            };
        };
        connect();
        return () => {
            closed = true;
            clearTimeout(retry);
            socket.close();
        };
    }, []);
    return live;
}
