// Patient profile store — the SINGLE source of truth for both the onboarding
// setup step and the Profile screen.
//
// Persistence is local-first with an *optimistic, failure-tolerated* backend
// PUT. We always write to localStorage synchronously (so standalone mode works
// with no backend at all), then fire a best-effort PUT to the Django API. The
// PUT is wrapped in try/catch and its failure is deliberately swallowed: the
// `/patients/me/` endpoint may not exist yet, the user may be offline, or the
// app may simply be running against mock data. None of that should lose the
// user's input or surface an error — the local copy is authoritative and the
// server sync is a bonus when it happens to be available.

import { apiFetch } from './api';
import { cleanName } from './displayName';

export interface PatientProfile {
  name?: string;
  age?: string; // kept as a string for form binding; '' when unset
  gender?: string; // '' | 'female' | 'male' | 'other'
  location?: string; // village / town, district
  phone?: string;
  // Self-reported vitals, kept on this device only. Plain strings for forms.
  heightCm?: string;
  weightKg?: string;
  bp?: string; // "118/76"
  heartRate?: string;
}

// Returns a message for the first vital that cannot be right, else null.
export function vitalsError(p: PatientProfile): string | null {
  const bad = (v: string | undefined, lo: number, hi: number) =>
    Boolean(v?.trim()) && !(Number(v) >= lo && Number(v) <= hi);
  if (bad(p.heightCm, 50, 250)) return 'Enter height in cm, between 50 and 250';
  if (bad(p.weightKg, 2, 300)) return 'Enter weight in kg, between 2 and 300';
  if (p.bp?.trim()) {
    const m = /^\s*(\d{2,3})\s*\/\s*(\d{2,3})\s*$/.exec(p.bp);
    if (!m || +m[1] < 60 || +m[1] > 260 || +m[2] < 30 || +m[2] > 160 || +m[1] <= +m[2])
      return 'Enter blood pressure like 120/80';
  }
  if (bad(p.heartRate, 25, 250)) return 'Enter heart rate between 25 and 250';
  return null;
}

export type BmiBand = 'below' | 'healthy' | 'above';

// BMI from stored height/weight. Bands use the Indian adult cut-offs
// (healthy 18.5-22.9); under 18 they do not apply, so no band is given.
export function bmiOf(p: PatientProfile): { value: number; band: BmiBand | null } | null {
  const h = Number(p.heightCm) / 100;
  const w = Number(p.weightKg);
  if (!(h > 0) || !(w > 0)) return null;
  const value = Math.round((w / (h * h)) * 10) / 10;
  const adult = Number(p.age) >= 18;
  return { value, band: !adult ? null : value < 18.5 ? 'below' : value < 23 ? 'healthy' : 'above' };
}

const key = (userId: string): string => `medic.profile.${userId}`;

// Read the stored profile. Returns {} on a cache miss or any parse error, so
// callers can always spread the result safely into form state.
export function getPatientProfile(userId: string): PatientProfile {
  if (typeof localStorage === 'undefined') return {};
  try {
    const raw = localStorage.getItem(key(userId));
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return {};
    // Drop a name that is only the synthetic placeholder address — older
    // builds seeded it here from the signed-in user, and it must never be
    // shown as the patient's name.
    const p = parsed as PatientProfile;
    return { ...p, name: cleanName(p.name) || undefined };
  } catch {
    return {};
  }
}

// Persist the profile. The localStorage write always succeeds; the backend PUT
// is optimistic and its failure is tolerated (see file header). Never throws.
export async function savePatientProfile(userId: string, profile: PatientProfile): Promise<void> {
  // Never persist (or sync) the synthetic placeholder as a name.
  // Merge, so a form that only knows some fields never erases the others.
  const p: PatientProfile = { ...getPatientProfile(userId), ...profile, name: cleanName(profile.name) || undefined };
  if (typeof localStorage !== 'undefined') {
    try {
      localStorage.setItem(key(userId), JSON.stringify(p));
    } catch {
      // Storage full / disabled — nothing we can do; keep going.
    }
  }
  try {
    await apiFetch('/patients/me/', {
      method: 'PUT',
      body: {
        age: p.age ? Number(p.age) : null,
        gender: p.gender,
        location: p.location,
        phone: p.phone,
        name: p.name,
      },
    });
  } catch {
    // Tolerated: endpoint may not exist yet / offline / standalone mode.
  }
}
