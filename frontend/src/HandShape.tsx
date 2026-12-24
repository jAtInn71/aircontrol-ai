/** Original drawings of the ASL letters: a right hand as another person sees it. */

type Part = { d: string; width?: number } | 'palm';

const FINGER_X = { little: 32, ring: 43, middle: 54, index: 65 };
type Finger = keyof typeof FINGER_X;

/** A straight finger; `lean` moves the tip sideways to spread the fingers. */
const up = (finger: Finger, lean = 0): Part => {
    const top = { little: 36, ring: 23, middle: 16, index: 22 }[finger];
    return { d: `M${FINGER_X[finger]} 68L${FINGER_X[finger] + lean} ${top}` };
};
/** Fingers folded into the palm. */
const fold = (...fingers: Finger[]): Part[] => fingers.map((f) => ({ d: `M${FINGER_X[f]} 60V76` }));
const line = (d: string, width?: number): Part => ({ d, width });

const thumbAcross = line('M68 95Q64 84 45 83');
const block = (d: string) => line(d, 34);

const SHAPES: Record<string, Part[]> = {
    A: ['palm', ...fold('little', 'ring', 'middle', 'index'), line('M69 94Q78 80 77 56')],
    B: [up('little'), up('ring'), up('middle'), up('index'), 'palm', line('M68 95Q62 82 42 80')],
    C: [block('M36 118V84'), line('M30 78C20 36 44 16 76 30'), line('M34 78C28 44 48 28 78 40'), line('M44 94Q66 102 80 82')],
    D: [line('M46 66V14'), block('M38 118V78'), line('M36 66C44 44 74 44 76 66'), line('M46 94Q66 94 75 74')],
    E: ['palm', line('M32 58V68'), line('M43 55V68'), line('M54 55V68'), line('M65 57V68'), line('M70 94Q64 81 34 82')],
    F: [up('little', -10), up('ring', -4), up('middle', 3), 'palm', line('M65 66Q74 50 86 62'), line('M68 95Q86 90 87 68')],
    G: [block('M8 74H34'), line('M42 78H52'), line('M44 88H50'), line('M40 62H92'), line('M34 58Q48 42 74 46')],
    H: [block('M8 74H34'), line('M44 88H50'), line('M40 74H94'), line('M40 62H92'), line('M34 78Q42 88 54 86')],
    I: [up('little'), 'palm', ...fold('ring', 'middle', 'index'), thumbAcross],
    K: [up('middle', -14), up('index', 6), 'palm', ...fold('little', 'ring'), line('M68 95Q70 78 59 58')],
    L: [up('index'), 'palm', ...fold('little', 'ring', 'middle'), line('M66 94Q80 90 95 82')],
    M: [block('M50 4V32'), line('M68 34V56'), line('M57 38V96'), line('M46 38V98'), line('M35 38V94')],
    N: [block('M50 4V32'), line('M68 34V56'), line('M57 38V58'), line('M46 38V98'), line('M35 38V94')],
    O: [block('M36 118V84'), line('M30 80C18 30 72 18 78 56'), line('M44 94Q70 94 78 64')],
    P: [block('M8 34H34'), line('M42 42L56 92'), line('M36 26L92 40'), line('M30 46Q46 62 62 56')],
    Q: [block('M38 4V32'), line('M52 34L62 98'), line('M26 38Q24 66 34 88')],
    R: [line('M54 68L69 17'), line('M65 68L51 20'), 'palm', ...fold('little', 'ring'), thumbAcross],
    S: ['palm', ...fold('little', 'ring', 'middle', 'index'), line('M70 94Q66 76 38 76')],
    T: ['palm', ...fold('little', 'ring'), line('M68 94L60 50'), line('M52 60V76'), line('M69 60V76')],
    U: [up('middle'), up('index'), 'palm', ...fold('little', 'ring'), thumbAcross],
    V: [up('middle', -12), up('index', 12), 'palm', ...fold('little', 'ring'), thumbAcross],
    W: [up('ring', -13), up('middle'), up('index', 13), 'palm', ...fold('little'), line('M68 95Q60 84 36 80')],
    X: [line('M65 68V38Q66 26 78 32V42'), 'palm', ...fold('little', 'ring', 'middle'), thumbAcross],
    Y: [line('M34 72L16 32'), 'palm', ...fold('ring', 'middle', 'index'), line('M66 92Q86 82 94 54')]
};
SHAPES.J = SHAPES.I;
SHAPES.Z = [up('index'), 'palm', ...fold('little', 'ring', 'middle'), thumbAcross];

const MOTION: Record<string, string> = {
    J: 'M14 34V58Q14 72 3 68M3 68l7 -5M3 68l6 6',
    Z: 'M76 8H96L78 26H97M97 26l-6 -5M97 26l-6 5'
};

const PALM = 'M27 70Q27 62 34 62H64Q71 62 71 70V90Q71 100 64 106V119H36V106Q27 100 27 90Z';

export default function HandShape({ sign, size }: { sign: string; size: number }) {
    return (
        <svg viewBox="-2 0 104 120" width={size} height={size} role="img" aria-label={`Hand shape for ${sign}`}>
            <g strokeLinecap="round" strokeLinejoin="round" fill="none">
                {SHAPES[sign].map((part, i) =>
                    part === 'palm' ? (
                        <path key={i} d={PALM} fill="#e9b48c" stroke="#5b3a29" strokeWidth="2.5" />
                    ) : (
                        <g key={i}>
                            <path d={part.d} stroke="#5b3a29" strokeWidth={(part.width ?? 11) + 2.5} />
                            <path d={part.d} stroke="#e9b48c" strokeWidth={(part.width ?? 11) - 2.5} />
                        </g>
                    )
                )}
                {MOTION[sign] && <path d={MOTION[sign]} stroke="currentColor" strokeWidth="3" />}
            </g>
        </svg>
    );
}
