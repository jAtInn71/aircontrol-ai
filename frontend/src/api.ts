import { useEffect, useState } from 'react';

export type Live = {
    mode: 'media' | 'mouse' | 'sign';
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
    last_action: { name: string; detail: string; at: number } | null;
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

export const ACTIONS: Record<string, string> = {
    none: 'Do nothing',
    volume: 'Change volume',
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
