// UI translation layer for the app shell and the patient journey.
//
// App.tsx provides the selected language through <LanguageContext.Provider>;
// components call `const t = useT()` and `t('key', { n: 3 })`. A key missing
// in a language falls back to English, so a partial dictionary never shows
// blank text. Strings live in ./strings/<code>.ts, English is the source.
import { createContext, useCallback, useContext } from 'react';
import { View } from '../types';
import { en, type Key } from './strings/en';
import { hi } from './strings/hi';
import { bn } from './strings/bn';
import { te } from './strings/te';
import { mr } from './strings/mr';
import { ta } from './strings/ta';
import { ur } from './strings/ur';
import { gu } from './strings/gu';
import { kn } from './strings/kn';
import { odia } from './strings/or';
import { ml } from './strings/ml';
import { pa } from './strings/pa';
import { assamese } from './strings/as';

export type { Key };
export type Vars = Record<string, string | number>;

const DICTS: Record<string, Partial<Record<Key, string>>> = {
    en, hi, bn, te, mr, ta, ur, gu, kn, or: odia, ml, pa, as: assamese,
};

export function translate(lang: string, key: Key, vars?: Vars): string {
    let s = DICTS[lang]?.[key] ?? en[key];
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
    return s;
}

export const LanguageContext = createContext<string>('en');

export const useLang = (): string => useContext(LanguageContext);

export function useT() {
    const lang = useContext(LanguageContext);
    return useCallback((key: Key, vars?: Vars) => translate(lang, key, vars), [lang]);
}

// BCP-47 tag for dates/numbers ("hi-IN", "ta-IN", "en-IN").
export const localeFor = (lang: string): string => `${lang}-IN`;

// Full screen names (sidebar, top bar). Views without a key keep VIEW_LABELS.
export const VIEW_KEY: Partial<Record<View, Key>> = {
    [View.Dashboard]: 'nav.dashboard',
    [View.PatientDashboard]: 'nav.dashboard',
    [View.PharmacyDashboard]: 'nav.dashboard',
    [View.MedChat]: 'nav.medchat',
    [View.SymptomChecker]: 'nav.symptomChecker',
    [View.FindDoctor]: 'nav.findDoctor',
    [View.HealthRecords]: 'nav.healthRecords',
    [View.RiskScreener]: 'nav.riskScreener',
    [View.PainLocator]: 'nav.painLocator',
    [View.Messages]: 'nav.messages',
    [View.Profile]: 'nav.profile',
    [View.Settings]: 'nav.settings',
    [View.Patients]: 'nav.patients',
    [View.Consultations]: 'nav.consultations',
    [View.Prescribe]: 'nav.prescribe',
    [View.PainReports]: 'nav.painReports',
    [View.Search]: 'nav.search',
    [View.Inventory]: 'nav.inventory',
    [View.PrescriptionQueue]: 'nav.prescriptionQueue',
    [View.Billing]: 'nav.billing',
    [View.AdminVerifications]: 'nav.verifications',
    [View.VideoCall]: 'nav.videoCall',
    [View.CompleteProfile]: 'nav.completeProfile',
};
