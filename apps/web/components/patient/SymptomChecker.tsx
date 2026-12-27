import React, { useEffect, useState } from 'react';
import { Icons } from '../ui/Icons';
import { View } from '../../types';
import { apiFetch } from '../../services/api';
import { useT, type Key } from '../../i18n';

interface SymptomCheckerProps {
    t?: any;
    language?: string;      // i18n code sent to the AI so guidance matches the UI language
    languageName?: string;
    setActiveView?: (view: View) => void;
}

interface Symptom {
    id: string;
    label: string;
    icon: keyof typeof Icons;
}

interface Condition {
    name: Key;
    desc: Key;
    pct: number;
}

// Django /api/ai/triage/ — three-layer engine (backend/ai/triage.py).
type Level = 'RED' | 'YELLOW' | 'GREEN' | 'BLUE';
type TriageReply =
    | { kind: 'question'; text: string; levelFloor: Level | null }
    | { kind: 'result'; level: Level; layerUsed: string; rationale: string; advice: string; trace: string[] };
interface TriageMsg { role: 'patient' | 'assistant'; text: string }

const LAYERS = ['L1', 'L2', 'L3', 'fallback'];

const SYMPTOMS: Symptom[] = [
    { id: 'fever', label: 'Fever', icon: 'thermometer' },
    { id: 'cough', label: 'Cough', icon: 'message' },
    { id: 'headache', label: 'Headache', icon: 'alert' },
    { id: 'fatigue', label: 'Fatigue', icon: 'clock' },
    { id: 'sorethroat', label: 'Sore throat', icon: 'heart' },
    { id: 'nausea', label: 'Nausea', icon: 'flask' },
    { id: 'bodyache', label: 'Body aches', icon: 'user' },
    { id: 'breath', label: 'Shortness of breath', icon: 'shield' },
    { id: 'dizzy', label: 'Dizziness', icon: 'globe' },
];

// Condition rows are bare on the canvas, hairline-separated. One rule beats
// threading an index prop through the map.
const SCOPED_CSS = `
.sc-conds > * + * { border-top: 1px solid rgba(29,26,40,.07); }
`;

// Footer sits under a hairline, 34px below the options (design.md §7).
const FOOTER: React.CSSProperties = { marginTop: 34, paddingTop: 20, borderTop: '1px solid rgba(29,26,40,.09)' };
// "Not yet" state for the ink primary — keeps the original pointer-events guard.
const INERT: React.CSSProperties = { background: 'rgba(255,255,255,.45)', color: 'var(--ink-4)', pointerEvents: 'none' };
const PCT: React.CSSProperties = {
    fontFamily: 'var(--display)', fontWeight: 600, fontSize: 21, letterSpacing: '-.02em',
    color: 'var(--ink)', width: 58, flexShrink: 0,
};

function buildConditions(selected: string[], severity: string | null): Condition[] {
    const base: Condition[] = [];
    const has = (id: string) => selected.includes(id);
    if (has('fever') || has('cough') || has('sorethroat')) base.push({ name: 'cond.cold', desc: 'cond.coldDesc', pct: 72 });
    if (has('headache') || has('fatigue')) base.push({ name: 'cond.tension', desc: 'cond.tensionDesc', pct: 58 });
    if (has('nausea') || has('dizzy')) base.push({ name: 'cond.gi', desc: 'cond.giDesc', pct: 44 });
    if (has('breath')) base.push({ name: 'cond.resp', desc: 'cond.respDesc', pct: 50 });
    if (has('bodyache')) base.push({ name: 'cond.myalgia', desc: 'cond.myalgiaDesc', pct: 40 });
    if (!base.length) base.push({ name: 'cond.nonspecific', desc: 'cond.nonspecificDesc', pct: 35 });
    if (severity === 'severe') base.forEach((c) => { c.pct = Math.min(95, c.pct + 12); });
    return base.sort((a, b) => b.pct - a.pct).slice(0, 3);
}

export const SymptomChecker: React.FC<SymptomCheckerProps> = ({ language = 'en', setActiveView }) => {
    const tr = useT();
    const [step, setStep] = useState(0);
    const [selected, setSelected] = useState<string[]>([]);
    const [severity, setSeverity] = useState<string | null>(null);
    const [duration, setDuration] = useState<string | null>(null);
    const [aiReply, setAiReply] = useState('');
    const [aiLoading, setAiLoading] = useState(false);
    const [notes, setNotes] = useState('');
    const [msgs, setMsgs] = useState<TriageMsg[]>([]);
    const [floor, setFloor] = useState<Level | null>(null);
    const [triage, setTriage] = useState<TriageReply | null>(null);
    const [answer, setAnswer] = useState('');
    const [triageBusy, setTriageBusy] = useState(false);

    const toggle = (id: string) => setSelected((s) => s.includes(id) ? s.filter((x) => x !== id) : [...s, id]);
    const reset = () => {
        setStep(0); setSelected([]); setSeverity(null); setDuration(null); setAiReply('');
        setNotes(''); setMsgs([]); setFloor(null); setTriage(null); setAnswer('');
    };

    const sendTriage = (history: TriageMsg[], levelFloor: Level | null) => {
        setTriageBusy(true);
        apiFetch<TriageReply>('/ai/triage/', { method: 'POST', body: { messages: history, levelFloor } })
            .then((r) => {
                setTriage(r);
                if (r.kind === 'question') {
                    setMsgs([...history, { role: 'assistant', text: r.text }]);
                    setFloor(r.levelFloor);
                }
            })
            .catch(() => { /* heuristic verdict below stays */ })
            .finally(() => setTriageBusy(false));
    };

    // On the results step, run the three-layer triage engine and ask the
    // server-side AI for free-text guidance in the user's language.
    useEffect(() => {
        if (step !== 3) return;
        let cancelled = false;
        setAiLoading(true);
        setAiReply('');
        const labels = SYMPTOMS.filter((s) => selected.includes(s.id)).map((s) => s.label).join(', ');
        const text = `Symptoms: ${labels || 'unspecified'}. Severity: ${severity ?? 'unspecified'}. Duration: ${duration ?? 'unspecified'} day(s).`;
        const opening: TriageMsg[] = [{ role: 'patient', text: notes.trim() ? `${text} ${notes.trim()}` : text }];
        setMsgs(opening);
        sendTriage(opening, null);
        apiFetch<{ reply: string }>('/ai/symptoms/', { method: 'POST', body: { symptoms: text, language } })
            .then((data) => { if (!cancelled) setAiReply(data.reply); })
            .catch(() => { /* panel simply doesn't render */ })
            .finally(() => { if (!cancelled) setAiLoading(false); });
        return () => { cancelled = true; };
    }, [step]);

    const submitAnswer = () => {
        if (!answer.trim()) return;
        const next: TriageMsg[] = [...msgs, { role: 'patient', text: answer.trim() }];
        setMsgs(next);
        setAnswer('');
        sendTriage(next, floor);
    };

    const severities = [
        { key: 'mild', lvl: tr('sev.mild'), desc: tr('sev.mildDesc') },
        { key: 'moderate', lvl: tr('sev.moderate'), desc: tr('sev.moderateDesc') },
        { key: 'severe', lvl: tr('sev.severe'), desc: tr('sev.severeDesc') },
    ];
    const durations = [
        { key: '1', lvl: tr('dur.1'), desc: tr('dur.1Desc') },
        { key: '3', lvl: tr('dur.3'), desc: tr('dur.3Desc') },
        { key: '7', lvl: tr('dur.7'), desc: tr('dur.7Desc') },
        { key: '8', lvl: tr('dur.8'), desc: tr('dur.8Desc') },
    ];
    const result = triage?.kind === 'result' ? triage : null;
    const urgent = result ? result.level !== 'BLUE' : severity === 'severe' || selected.includes('breath');
    const conditions = buildConditions(selected, severity);
    // Emergency line with the number kept as a tap-to-call link.
    const [redPre, redPost = ''] = tr('sc.redSafety').split('{num}');

    return (
        <div className="content-inner fade-up">
            <style>{SCOPED_CSS}</style>

            {/* No 40px page title here: the step question is this screen's one
                oversized element, so the heading becomes a section label. */}
            <p className="fr-label" style={{ marginBottom: 18 }}>{tr('sc.label')}</p>

            <div className="sc-steps">{[0, 1, 2, 3].map((i) => <div key={i} className={`sc-step ${i <= step ? 'done' : ''}`} />)}</div>

            {step === 0 && (
                <div className="fade-up">
                    <h2 className="sc-q">{tr('sc.q1')}</h2>
                    <p className="sc-help">{tr('sc.h1')}</p>
                    <div className="sym-grid">{SYMPTOMS.map((s) => {
                        const I = Icons[s.icon] || Icons.heart;
                        const sel = selected.includes(s.id);
                        return (
                            <button key={s.id} className={`sym ${sel ? 'sel' : ''}`} onClick={() => toggle(s.id)}>
                                <span className="ico"><I size={18} /></span>{tr(`sym.${s.id}` as Key)}
                                <span className="check"><Icons.check size={18} /></span>
                            </button>
                        );
                    })}</div>
                    <div className="sc-footer" style={FOOTER}>
                        <span style={{ fontSize: 13, color: 'var(--ink-2)' }}>{tr('sc.selected', { n: selected.length })}</span>
                        <button className="fr-btn fr-btn-ink" onClick={() => selected.length && setStep(1)} style={selected.length ? undefined : INERT}>{tr('common.continue')} <Icons.arrow size={17} /></button>
                    </div>
                </div>
            )}

            {step === 1 && (
                <div className="fade-up">
                    <h2 className="sc-q">{tr('sc.q2')}</h2>
                    <p className="sc-help">{tr('sc.h2')}</p>
                    <div className="scale-row">{severities.map((s) => (
                        <button key={s.key} className={`scale-btn ${severity === s.key ? 'sel' : ''}`} onClick={() => setSeverity(s.key)}>
                            <div className="lvl">{s.lvl}</div><div className="desc">{s.desc}</div>
                        </button>
                    ))}</div>
                    <div className="sc-footer" style={FOOTER}>
                        <button className="fr-btn fr-btn-ghost" onClick={() => setStep(0)}>{tr('common.back')}</button>
                        <button className="fr-btn fr-btn-ink" onClick={() => severity && setStep(2)} style={severity ? undefined : INERT}>{tr('common.continue')} <Icons.arrow size={17} /></button>
                    </div>
                </div>
            )}

            {step === 2 && (
                <div className="fade-up">
                    <h2 className="sc-q">{tr('sc.q3')}</h2>
                    <p className="sc-help">{tr('sc.h3')}</p>
                    <div className="scale-row">{durations.map((d) => (
                        <button key={d.key} className={`scale-btn ${duration === d.key ? 'sel' : ''}`} onClick={() => setDuration(d.key)}>
                            <div className="lvl">{d.lvl}</div><div className="desc">{d.desc}</div>
                        </button>
                    ))}</div>
                    <textarea
                        className="fr-field"
                        style={{ marginTop: 22, width: '100%', minHeight: 72, resize: 'vertical' }}
                        placeholder={tr('sc.notesPlaceholder')}
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                    />
                    <div className="sc-footer" style={FOOTER}>
                        <button className="fr-btn fr-btn-ghost" onClick={() => setStep(1)}>{tr('common.back')}</button>
                        <button className="fr-btn fr-btn-ink" onClick={() => duration && setStep(3)} style={duration ? undefined : INERT}>{tr('sc.seeGuidance')} <Icons.arrow size={17} /></button>
                    </div>
                </div>
            )}

            {step === 3 && (
                <div className="fade-up">
                    {/* The verdict is the results step's one oversized line — no
                        banner, no red panel, no second competing numeral. */}
                    <h2 className="sc-q">
                        {result ? tr(`level.${result.level}`)
                            : triage?.kind === 'question' ? tr('sc.oneMore')
                            : triageBusy ? tr('sc.assessing')
                            : urgent ? tr('sc.considerDoctor') : tr('level.BLUE')}
                    </h2>
                    <p className="sc-help" style={{ marginBottom: 20 }}>
                        {result ? tr(`advice.${result.level}`)
                            : triage?.kind === 'question' ? triage.text
                            : urgent ? tr('sc.recommend') : tr('sc.mildAdvice')}
                    </p>

                    {triage?.kind === 'question' && (
                        <div className="fr-composer" style={{ position: 'static', marginBottom: 20 }}>
                            <input
                                value={answer}
                                onChange={(e) => setAnswer(e.target.value)}
                                onKeyDown={(e) => e.key === 'Enter' && submitAnswer()}
                                placeholder={tr('sc.answerPlaceholder')}
                                disabled={triageBusy}
                            />
                            <button className="fr-btn fr-btn-ink" onClick={submitAnswer} disabled={triageBusy}><Icons.send size={16} /></button>
                        </div>
                    )}

                    {/* Urgency and the medical disclaimer share one safety note:
                        a 4px accent bar, never a red panel. */}
                    <div className="fr-safety">
                        <span style={{ width: 4, flexShrink: 0, borderRadius: 999, background: 'var(--alert)' }} />
                        <p>
                            {result?.level === 'RED'
                                ? <>{redPre}<a href="tel:112">112</a>{redPost}</>
                                : tr(urgent ? 'sc.urgentSafety' : 'sc.generalSafety')}
                        </p>
                    </div>

                    {result && (
                        <div style={{ marginTop: 28 }}>
                            <p className="fr-label">{tr('sc.why', { layer: LAYERS.includes(result.layerUsed) ? tr(`layer.${result.layerUsed}` as Key) : result.layerUsed })}</p>
                            <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 13, lineHeight: 1.6, color: 'var(--ink-2)' }}>
                                {result.trace.map((line, i) => <li key={i}>{line}</li>)}
                            </ul>
                        </div>
                    )}

                    {(aiLoading || aiReply) && (
                        <div className="fr-glass-2" style={{ marginTop: 34 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
                                <span className="fr-orb fr-orb-sm" style={{ width: 22, height: 22 }} />
                                <p className="fr-label" style={{ margin: 0 }}>{tr('sc.guidanceTitle')}</p>
                            </div>
                            {aiLoading
                                ? <p style={{ margin: 0, fontSize: 13, color: 'var(--ink-3)' }}>{tr('sc.gettingGuidance')}</p>
                                : <p style={{ margin: 0, fontSize: 14.5, lineHeight: 1.6, color: 'var(--ink)', whiteSpace: 'pre-line' }}>{aiReply}</p>
                            }
                        </div>
                    )}

                    <div style={{ marginTop: 46 }}>
                        <p className="fr-label">{tr('sc.conditions')}</p>
                        <div className="sc-conds">{conditions.map((c) => (
                            <div key={c.name} style={{ display: 'flex', alignItems: 'center', gap: 18, padding: '15px 0' }}>
                                <span style={PCT}>{c.pct}%</span>
                                <div style={{ flex: 1, minWidth: 0 }}>
                                    <p style={{ margin: 0, fontSize: 15, fontWeight: 500, color: 'var(--ink)' }}>{tr(c.name)}</p>
                                    <p className="fr-meta" style={{ marginTop: 3, fontSize: 12.5 }}>{tr(c.desc)}</p>
                                    <div className="bar" style={{ marginTop: 10 }}><i style={{ width: c.pct + '%' }} /></div>
                                </div>
                            </div>
                        ))}</div>
                    </div>

                    <div className="sc-footer" style={FOOTER}>
                        <button className="fr-btn fr-btn-ghost" onClick={reset}>{tr('sc.startOver')}</button>
                        {result?.level === 'RED'
                            ? <a className="fr-btn fr-btn-ink" href="tel:112"><Icons.phone size={17} /> {tr('sc.call', { num: 112 })}</a>
                            : <button className="fr-btn fr-btn-ink" onClick={() => setActiveView?.(View.FindDoctor)}><Icons.stethoscope size={17} /> {tr('nav.findDoctor')}</button>}
                    </div>
                </div>
            )}
        </div>
    );
};
