import React, { useEffect, useMemo, useState } from 'react';
import { Icons } from './ui/Icons';
import { apiFetch } from '../services/api';
import { bmiOf, getPatientProfile } from '../services/patientProfile';
import { Doctor, DoctorStatus, View, User } from '../types';
import { initials } from './ui/primitives';
import { useT, useLang, localeFor, type Key } from '../i18n';

// Patient Web Dashboard — desktop expression of Frosted Care (design.md +
// the "Patient Web Dashboard" claude.ai/design screen). Two columns: the
// main column keeps the §7 order (greeting → primary object on glass →
// hairline data → service grid → secondary glass block); the 356px rail
// holds the Care Assistant card, today's medications and the latest labs.

interface PatientDashboardProps {
    t?: any;
    setActiveView?: (view: View) => void;
    user?: User | null;
}

// Backend GET /api/doctors/ row (camelCase via djangorestframework-camel-case).
interface DoctorRow {
    id: number | string;
    name: string;
    speciality?: string;
    hospitalName?: string;
    city?: string;
    latitude?: number | null;
    longitude?: number | null;
    status?: string;
}

interface MedicationRow {
    id: number | string;
    name: string;
    dosage?: string;
    frequency?: string;
    prescribedBy?: string;
    active?: boolean;
}

interface LabResultRow {
    id: number | string;
    testName: string;
    value?: string | number;
    unit?: string;
    referenceRange?: string;
    resultDate?: string | null;
    abnormal?: boolean;
}

// Unwrap either a paginated ({results}) or plain-array response.
const unwrap = <T,>(data: unknown): T[] => {
    if (Array.isArray(data)) return data as T[];
    if (data && typeof data === 'object' && Array.isArray((data as any).results)) return (data as any).results;
    return [];
};

const toDoctor = (r: DoctorRow): Doctor => ({
    id: String(r.id),
    name: r.name,
    speciality: r.speciality ?? '',
    hospitalName: r.hospitalName ?? '',
    city: r.city ?? '',
    latitude: r.latitude ?? null,
    longitude: r.longitude ?? null,
    status: (r.status as DoctorStatus) ?? DoctorStatus.Unavailable,
});

const greetingFor = (hour: number): Key => {
    if (hour < 5 || hour >= 20) return 'home.night';
    if (hour < 12) return 'home.morning';
    if (hour < 17) return 'home.afternoon';
    return 'home.evening';
};

interface ConsultationRow {
    id: number | string;
    title?: string;
    doctor?: string;
    date?: string; // free-form display date, e.g. "July 20, 2026"
    time?: string;
    status?: string;
}

const DAY_MS = 86_400_000;

// Earliest consultation that is not completed and is dated today or later.
const nextVisit = (rows: ConsultationRow[]): (ConsultationRow & { days: number }) | null => {
    const today = new Date().setHours(0, 0, 0, 0);
    return rows
        .filter((c) => c.status !== 'completed')
        .map((c) => ({ ...c, days: Math.round((new Date(c.date ?? '').setHours(0, 0, 0, 0) - today) / DAY_MS) }))
        .filter((c) => c.days >= 0) // NaN (unreadable date) is dropped too
        .sort((a, b) => a.days - b.days)[0] ?? null;
};

const BMI_LABEL = { below: 'home.belowRange', healthy: 'home.healthyRange', above: 'home.aboveRange' } as const;

// The 11.5px uppercase section label §4 uses in place of headings.
const Label: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
    <p className="fr-label" style={style}>{children}</p>
);

// Four lines cross-fading on a 14s loop at 3.5s offsets (§6) — the rail
// composer that hands off to the Care Assistant.
const PILL_QUESTIONS: Key[] = ['assist.ask', 'assist.isItMeds', 'assist.refill', 'assist.summarise'];

const PREP_TOTAL = 6;
const PREP_DONE = 2;
const PREP_OPEN: { text: Key; mark: Key; warn: boolean }[] = [
    { text: 'home.prep1', mark: 'home.prep1Mark', warn: true },
    { text: 'home.prep2', mark: 'home.prep2Mark', warn: false },
    { text: 'home.prep3', mark: 'home.prep3Mark', warn: false },
];

export const PatientDashboard: React.FC<PatientDashboardProps> = ({ setActiveView, user }) => {
    const go = (view: View) => setActiveView?.(view);
    const tr = useT();
    const lang = useLang();

    const profile = useMemo(() => (user?.id ? getPatientProfile(user.id) : {}), [user?.id]);
    const displayName = (profile.name?.trim() || user?.name?.trim() || '').trim();
    const firstName = displayName.split(' ')[0] || 'there';

    const now = new Date();
    const greeting = tr(greetingFor(now.getHours()));
    const dateLine = now.toLocaleDateString(localeFor(lang), { weekday: 'short', day: 'numeric', month: 'long' });

    // Live data: doctor directory (approved doctors only), the patient's own
    // medications and lab results (RBAC-scoped server-side).
    const [doctors, setDoctors] = useState<Doctor[]>([]);
    const [visits, setVisits] = useState<ConsultationRow[]>([]);
    const [visitsLoading, setVisitsLoading] = useState(true);
    const [visitsError, setVisitsError] = useState(false);
    const [meds, setMeds] = useState<MedicationRow[]>([]);
    const [labs, setLabs] = useState<LabResultRow[]>([]);

    useEffect(() => {
        let cancelled = false;
        apiFetch('/consultations/')
            .then((data) => { if (!cancelled) setVisits(unwrap<ConsultationRow>(data)); })
            .catch(() => { if (!cancelled) setVisitsError(true); })
            .finally(() => { if (!cancelled) setVisitsLoading(false); });
        apiFetch('/doctors/')
            .then((data) => { if (!cancelled) setDoctors(unwrap<DoctorRow>(data).map(toDoctor)); })
            .catch(() => { /* tile falls back to "browse the directory" */ });
        apiFetch('/medications/')
            .then((data) => { if (!cancelled) setMeds(unwrap<MedicationRow>(data)); })
            .catch(() => { /* keep the empty state */ });
        apiFetch('/lab-results/')
            .then((data) => { if (!cancelled) setLabs(unwrap<LabResultRow>(data)); })
            .catch(() => { /* keep the empty state */ });
        return () => {
            cancelled = true;
        };
    }, []);

    const visit = nextVisit(visits);
    const bmi = bmiOf(profile);
    const missing = tr('home.notAdded');
    const activeMeds = meds.filter((m) => m.active !== false);
    const railMeds = [...meds].sort((a, b) => Number(a.active === false) - Number(b.active === false)).slice(0, 3);
    const flaggedLabs = labs.filter((l) => l.abnormal).length;
    const railLabs = [...labs].sort((a, b) => Number(Boolean(b.abnormal)) - Number(Boolean(a.abnormal))).slice(0, 3);
    const prepLeft = PREP_TOTAL - PREP_DONE;

    // Service tiles carry a live sub-line each (design: "4 in your care team").
    const tiles = [
        {
            key: 'doctors', label: tr('nav.doctors'), tint: 'fr-tile-doctors', view: View.FindDoctor,
            icon: <Icons.pin size={22} />, sub: doctors.length ? tr('home.careTeam', { n: doctors.length }) : tr('home.browseDirectory'),
        },
        {
            key: 'meds', label: tr('home.meds'), tint: 'fr-tile-meds', view: View.HealthRecords,
            icon: <Icons.pill size={22} />, sub: activeMeds.length ? tr('home.activeCount', { n: activeMeds.length }) : tr('home.nothingOnRecord'),
        },
        {
            key: 'records', label: tr('home.records'), tint: 'fr-tile-records', view: View.HealthRecords,
            icon: <Icons.records size={22} />, sub: tr('home.viewHistory'),
        },
        {
            key: 'labs', label: tr('home.labs'), tint: 'fr-tile-labs', view: View.HealthRecords,
            icon: <Icons.flask size={22} />, sub: flaggedLabs ? tr('home.flagged', { n: flaggedLabs }) : tr('home.allInRange'),
        },
    ];

    // 48px ring, r=20.5, stroke-width 4 (§6). Circumference ≈ 129.
    const ringLen = 2 * Math.PI * 20.5;
    const ringOffset = ringLen * (1 - PREP_DONE / PREP_TOTAL);

    return (
        <div className="content-inner fade-up fr-web" style={{ maxWidth: 1280 }}>
            {/* ════ main column ═══════════════════════════════════════════ */}
            <main style={{ minWidth: 0 }}>
                {/* ── greeting: the ONE big thing on this screen ─────────── */}
                <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 24, marginBottom: 30 }}>
                    <div style={{ minWidth: 0 }}>
                        <p className="fr-date">{dateLine}</p>
                        <h1 className="fr-greet">{greeting}, {firstName}</h1>
                    </div>
                    {visit && <p className="fr-note">{tr('home.prepLeft', { n: prepLeft })}<br />{tr('home.prepLeft2')}</p>}
                </div>

                {/* ── the ONE primary object, on heavy glass ─────────────── */}
                <div className="fr-glass fr-hero" style={{ marginBottom: 34, padding: '22px 24px' }}>
                    {visitsLoading ? (
                        <p className="fr-meta" style={{ margin: 0 }}>{tr('home.loadingTeam')}</p>
                    ) : !visit ? (
                        <>
                            <div style={{ flex: 1, minWidth: 0 }}>
                                <span className="fr-label" style={{ display: 'block', marginBottom: 5 }}>{tr('home.next')}</span>
                                <p className="fr-name">{tr('home.nothingScheduled')}</p>
                                <p className="fr-meta">
                                    {visitsError ? tr('home.directoryDown') : tr('home.bookHint')}
                                </p>
                            </div>
                            <button className="fr-btn fr-btn-ink" onClick={() => go(View.FindDoctor)}>
                                <Icons.search size={15} /> {tr('nav.findDoctor')}
                            </button>
                        </>
                    ) : (
                        <>
                            <span className="fr-avatar" style={{ width: 52, height: 52, fontSize: 16, flexShrink: 0 }}>
                                {initials(visit.doctor ?? '')}
                            </span>
                            <div style={{ flex: 1, minWidth: 0 }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 5 }}>
                                    <span className="fr-label" style={{ margin: 0 }}>{tr('home.next')}</span>
                                    <span className="fr-chip fr-chip-ok">
                                        {new Intl.RelativeTimeFormat(localeFor(lang), { numeric: 'auto' }).format(visit.days, 'day')}
                                    </span>
                                </div>
                                <p className="fr-name">{visit.doctor}</p>
                                <p className="fr-meta">
                                    {[visit.title, visit.date, visit.time].filter(Boolean).join(' · ')}
                                </p>
                            </div>
                            <div style={{ display: 'flex', gap: 9, flexShrink: 0 }}>
                                <button className="fr-btn fr-btn-ink" onClick={() => go(View.FindDoctor)}>
                                    <Icons.video size={15} /> {tr('home.joinVideo')}
                                </button>
                                <button className="fr-btn fr-btn-ghost" onClick={() => go(View.Messages)}>
                                    {tr('home.reschedule')}
                                </button>
                            </div>
                        </>
                    )}
                </div>

                {/* ── hairline data section: the ONE oversized numeral ───── */}
                <div className="fr-body-grid" style={{ marginBottom: 34 }}>
                    <div>
                        <Label>{tr('home.body')}</Label>
                        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 14 }}>
                            {bmi && <p className="fr-metric">{bmi.value.toFixed(1)}</p>}
                            <div style={{ paddingBottom: 5 }}>
                                <p style={{ margin: 0, fontSize: 13, fontWeight: 500, color: 'var(--ink)' }}>BMI</p>
                                {bmi?.band && (
                                    <p style={{ margin: '4px 0 0', fontSize: 13, color: bmi.band === 'healthy' ? 'var(--ok)' : 'var(--warn)' }}>{tr(BMI_LABEL[bmi.band])}</p>
                                )}
                                {!bmi && <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--ink-2)' }}>{missing}</p>}
                            </div>
                        </div>
                    </div>
                    <div>
                        {bmi && (
                            <div className="fr-track" style={{ marginBottom: 22 }}>
                                {/* 15 to 33 spans the track */}
                                <i style={{ left: `${Math.min(100, Math.max(0, ((bmi.value - 15) / 18) * 100))}%` }} />
                            </div>
                        )}
                        <div className="fr-facts" style={{ gap: 26 }}>
                            <div><p className="k">{tr('home.age')}</p><p className="v">{profile.age?.trim() || missing}</p></div>
                            <div style={{ whiteSpace: 'nowrap' }}><p className="k">{tr('home.height')}</p><p className="v">{profile.heightCm ? `${profile.heightCm} cm` : missing}</p></div>
                            <div style={{ whiteSpace: 'nowrap' }}><p className="k">{tr('home.weight')}</p><p className="v">{profile.weightKg ? `${profile.weightKg} kg` : missing}</p></div>
                            <div style={{ whiteSpace: 'nowrap' }}><p className="k">{tr('home.bp')}</p><p className="v">{profile.bp || missing}</p></div>
                            <div style={{ whiteSpace: 'nowrap' }}><p className="k">{tr('home.hr')}</p><p className="v">{profile.heartRate ? `${profile.heartRate} bpm` : missing}</p></div>
                        </div>
                        {!(profile.heightCm && profile.weightKg && profile.bp && profile.heartRate) && (
                            <button className="fr-btn fr-btn-ghost" style={{ marginTop: 20 }} onClick={() => go(View.Profile)}>
                                {tr('home.addMeasurements')}
                            </button>
                        )}
                    </div>
                </div>

                {/* ── service grid ───────────────────────────────────────── */}
                <Label style={{ marginBottom: 16 }}>{tr('home.goTo')}</Label>
                <div className="fr-tiles" style={{ gap: 12, marginBottom: 40 }}>
                    {tiles.map((s) => (
                        <button key={s.key} className={`fr-tile fr-tile-v ${s.tint}`} onClick={() => go(s.view)}>
                            {s.icon}
                            <span>
                                <span className="tt" style={{ display: 'block' }}>{s.label}</span>
                                <span className="ts" style={{ display: 'block' }}>{s.sub}</span>
                            </span>
                        </button>
                    ))}
                </div>

                {/* ── secondary glass block: only when there is a visit to prepare for ── */}
                {visit && <>
                <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 16 }}>
                    <Label style={{ margin: 0 }}>{tr('home.prepTitle')}</Label>
                    <button
                        onClick={() => go(View.HealthRecords)}
                        style={{ border: 'none', background: 'none', padding: 0, fontSize: 13, fontWeight: 500, color: 'var(--primary)', cursor: 'pointer' }}
                    >
                        {tr('home.prepAll', { n: PREP_TOTAL })}
                    </button>
                </div>
                <div className="fr-glass-2 fr-prep" style={{ padding: '22px 24px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 15 }}>
                        <div className="fr-ring">
                            <svg width="48" height="48" viewBox="0 0 48 48">
                                <circle cx="24" cy="24" r="20.5" fill="none" stroke="rgba(29,26,40,.1)" strokeWidth="4" />
                                <circle
                                    cx="24" cy="24" r="20.5" fill="none"
                                    stroke="#8F7BD8" strokeWidth="4" strokeLinecap="round"
                                    strokeDasharray={ringLen} strokeDashoffset={ringOffset}
                                    transform="rotate(-90 24 24)"
                                />
                            </svg>
                            <span>{PREP_DONE}/{PREP_TOTAL}</span>
                        </div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                            <p style={{ margin: 0, fontSize: 15, fontWeight: 500, color: 'var(--ink)' }}>{tr('home.prepDone')}</p>
                            <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--ink-2)', lineHeight: 1.45 }}>
                                {tr('home.prepFinish')}
                            </p>
                        </div>
                    </div>
                    <div className="list">
                        {PREP_OPEN.map((item) => (
                            <div className="fr-todo" key={item.text}>
                                <span className="ck" />
                                <p style={{ margin: 0, flex: 1, fontSize: 15, color: 'var(--ink)' }}>{tr(item.text)}</p>
                                <span style={{ fontSize: 12, fontWeight: 500, color: item.warn ? 'var(--warn)' : 'var(--ink-3)' }}>
                                    {tr(item.mark)}
                                </span>
                            </div>
                        ))}
                    </div>
                </div>
                </>}
            </main>

            {/* ════ rail: assistant · meds · labs ═════════════════════════ */}
            <aside style={{ minWidth: 0, display: 'flex', flexDirection: 'column', gap: 28 }}>
                {/* Care Assistant card — the rail's only heavy-glass element. */}
                <div className="fr-float" style={{ borderRadius: 26, padding: 20 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18 }}>
                        <span className="fr-orb" style={{ width: 34, height: 34 }} />
                        <div style={{ flex: 1, minWidth: 0 }}>
                            <p className="fr-name fr-name-sm">{tr('assist.title')}</p>
                            <p style={{ margin: '2px 0 0', fontSize: 12, color: 'var(--ink-3)' }}>{tr('assist.subtitle')}</p>
                        </div>
                    </div>
                    <div className="fr-bubble-ai" style={{ marginBottom: 14 }}>
                        <p>
                            {flaggedLabs > 0
                                ? tr('assist.flagged', { n: flaggedLabs })
                                : tr('assist.intro')}
                        </p>
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 16 }}>
                        <button className="fr-suggest" onClick={() => go(View.MedChat)}>{tr('assist.explainLabs')}</button>
                        <button className="fr-suggest" onClick={() => go(View.MedChat)}>{tr('assist.prepMe')}</button>
                    </div>
                    <button className="fr-pill-inline" onClick={() => go(View.MedChat)} title={tr('assist.title')}>
                        <span className="fr-pill-qs">
                            {PILL_QUESTIONS.map((q, i) => (
                                <p key={q} style={{ animationDelay: `${i * 3.5}s` }}>{tr(q)}</p>
                            ))}
                        </span>
                        <span className="fr-pill-go"><Icons.arrow size={16} /></span>
                    </button>
                </div>

                {/* Today's meds — bare rows on the canvas, hairline separated. */}
                <div>
                    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 16 }}>
                        <Label style={{ margin: 0 }}>{tr('home.todaysMeds')}</Label>
                        <button
                            onClick={() => go(View.HealthRecords)}
                            style={{ border: 'none', background: 'none', padding: 0, fontSize: 13, fontWeight: 500, color: 'var(--primary)', cursor: 'pointer' }}
                        >
                            {tr('common.all')}
                        </button>
                    </div>
                    {railMeds.length === 0 ? (
                        <p className="fr-meta" style={{ margin: 0 }}>{tr('home.noMeds')}</p>
                    ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                            {railMeds.map((m) => (
                                <div className="fr-li" key={m.id}>
                                    {/* ponytail: no dose-schedule data yet — active reads as due
                                        (dashed), inactive as completed (check). */}
                                    {m.active === false ? (
                                        <span className="fr-ck done"><Icons.check size={12} /></span>
                                    ) : (
                                        <span className="fr-ck" />
                                    )}
                                    <div style={{ flex: 1, minWidth: 0 }}>
                                        <p className="li-t">{[m.name, m.dosage].filter(Boolean).join(' ')}</p>
                                        <p className="li-s">{[m.frequency, m.prescribedBy].filter(Boolean).join(' · ') || (m.active === false ? tr('home.completed') : tr('home.active'))}</p>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>

                {/* Latest labs — accent bar is the only colour (4px, §6). */}
                <div>
                    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 16 }}>
                        <Label style={{ margin: 0 }}>{tr('home.latestLabs')}</Label>
                        <button
                            onClick={() => go(View.HealthRecords)}
                            style={{ border: 'none', background: 'none', padding: 0, fontSize: 13, fontWeight: 500, color: 'var(--primary)', cursor: 'pointer' }}
                        >
                            {tr('home.viewPanel')}
                        </button>
                    </div>
                    {railLabs.length === 0 ? (
                        <p className="fr-meta" style={{ margin: 0 }}>{tr('home.noLabs')}</p>
                    ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                            {railLabs.map((l) => (
                                <div className="fr-li" key={l.id}>
                                    <span
                                        className="fr-lab-bar"
                                        style={{ background: l.abnormal ? 'var(--alert)' : 'rgba(78,156,127,.6)' }}
                                    />
                                    <div style={{ flex: 1, minWidth: 0 }}>
                                        <p className="li-t">{l.testName}</p>
                                        <p className="li-s">{l.referenceRange ? tr('home.ref', { range: l.referenceRange }) : (l.unit || '')}</p>
                                    </div>
                                    <p className="li-v">{l.value ?? '—'}</p>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </aside>
        </div>
    );
};
