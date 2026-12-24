import { useState } from 'react';
import type { Live } from '../api';
import { Segmented } from '../ui';
import LettersTab from './LettersTab';
import WordsTab from './WordsTab';

type Tab = 'words' | 'letters';

export default function SignPage({ live }: { live: Live | null }) {
    const [tab, setTab] = useState<Tab>(() => (localStorage.getItem('sign-tab') === 'letters' ? 'letters' : 'words'));
    return (
        <>
            <Segmented<Tab>
                label="What to sign"
                options={[
                    ['words', 'Words and sentences'],
                    ['letters', 'Letters']
                ]}
                value={tab}
                onChange={(next) => {
                    localStorage.setItem('sign-tab', next);
                    setTab(next);
                }}
            />
            {tab === 'words' ? <WordsTab live={live} /> : <LettersTab live={live} />}
        </>
    );
}
