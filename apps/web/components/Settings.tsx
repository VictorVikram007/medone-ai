import React, { useState } from 'react';
import { useToast } from './ui/primitives';
import { getServer, normaliseServer, setServer } from '../services/api';
import { useLang } from '../i18n';
import { languages } from '../data/translations';

interface SettingsProps {
  t?: any;
}

type ToggleKey = 'appt' | 'meds' | 'news' | 'twofa' | 'share';

interface SettingGroup {
  title: string;
  rows: [ToggleKey, string, string][];
}

// The `.toggle` track is 46×27 by design; transparent top/bottom borders grow
// the clickable box to 44px without painting (background-clip keeps the pill
// at 27px), so the hit target clears the design.md §8 floor.
const TOGGLE_HIT: React.CSSProperties = {
  height: 44,
  borderTop: '8.5px solid transparent',
  borderBottom: '8.5px solid transparent',
  backgroundClip: 'padding-box',
};

// `.set-row` already carries 17px of vertical padding, which supplies the
// 16–18px gap under a section label and — doubled between two rows — the 34px
// between sections (design.md §7).
const LABEL: React.CSSProperties = { marginBottom: 0 };
const SECTION: React.CSSProperties = { marginTop: 17 };

export const Settings: React.FC<SettingsProps> = () => {
  const toast = useToast();
  const [toggles, setToggles] = useState<Record<ToggleKey, boolean>>({
    appt: true,
    meds: true,
    news: false,
    twofa: true,
    share: false,
  });

  const flip = (k: ToggleKey) => setToggles(prev => ({ ...prev, [k]: !prev[k] }));
  const lang = useLang();
  const langName = (languages as { code: string; name: string }[]).find(l => l.code === lang)?.name ?? lang;

  // Server address: lets the Android build reach the laptop on any network.
  const [server, setServerInput] = useState(getServer().replace(/^https?:\/\//, '').replace(/\/api$/, ''));
  const [checking, setChecking] = useState(false);
  const testServer = async () => {
    const base = normaliseServer(server);
    if (!base) return;
    setChecking(true);
    try {
      const r = await fetch(`${base}/health/`, { signal: AbortSignal.timeout(5000) });
      toast(r.ok ? `Connected to ${base}` : `Server answered ${r.status}`);
    } catch {
      toast(`Cannot reach ${base} — check Wi-Fi and that the backend is running`);
    } finally {
      setChecking(false);
    }
  };

  const groups: SettingGroup[] = [
    {
      title: 'Notifications',
      rows: [
        ['appt', 'Appointment reminders', 'Get notified 24 hours before a visit'],
        ['meds', 'Medication reminders', 'Daily reminders for your prescriptions'],
        ['news', 'Health tips & newsletter', 'Occasional wellness content'],
      ],
    },
    {
      title: 'Privacy & Security',
      rows: [
        ['twofa', 'Two-factor authentication', 'Extra security on every login'],
        ['share', 'Share records with care team', 'Let your doctors view your records'],
      ],
    },
  ];

  return (
    <div className="content-inner fade-up">
      <div className="page-head">
        <div className="eyebrow">Preferences</div>
        <h1 className="page-title">Settings</h1>
        <p className="page-sub">Manage notifications, privacy, and your account.</p>
      </div>

      {/* Glass is earned: one panel for the whole list, section labels group
          the rows, hairlines separate them (design.md §1/§4). */}
      <div className="fr-glass" style={{ marginTop: 16 }}>
        {groups.map((g, gi) => (
          <section key={g.title} style={gi ? SECTION : undefined}>
            <p className="fr-label" style={LABEL}>{g.title}</p>
            {g.rows.map(([key, title, sub]) => (
              <div className="set-row" key={key}>
                <div className="sinfo">
                  <div className="st">{title}</div>
                  <div className="ss">{sub}</div>
                </div>
                <button
                  className={`toggle ${toggles[key] ? 'on' : ''}`}
                  style={TOGGLE_HIT}
                  onClick={() => flip(key)}
                >
                  <i />
                </button>
              </div>
            ))}
          </section>
        ))}

        <section style={SECTION}>
          <p className="fr-label" style={LABEL}>Server</p>
          <div className="set-row" style={{ flexWrap: 'wrap', gap: 10 }}>
            <div className="sinfo" style={{ minWidth: 200 }}>
              <div className="st">Server address</div>
              <div className="ss">Laptop running the backend, e.g. 192.168.137.1 (Windows hotspot) or 192.168.1.15</div>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <input
                className="fr-field"
                aria-label="Server address"
                value={server}
                onChange={e => setServerInput(e.target.value)}
                placeholder="192.168.137.1:8000"
                inputMode="url"
                style={{ width: 200 }}
              />
              <button className="fr-btn fr-btn-ghost" onClick={testServer} disabled={checking}>
                {checking ? 'Testing…' : 'Test'}
              </button>
              <button className="fr-btn fr-btn-ink" onClick={() => setServer(server)}>Save</button>
            </div>
          </div>
        </section>

        <section style={SECTION}>
          <p className="fr-label" style={LABEL}>Account</p>
          <div className="set-row">
            <div className="sinfo">
              <div className="st">Language</div>
              <div className="ss">Interface and content language</div>
            </div>
            <span className="fr-meta" title="Change it from the language menu in the top bar">{langName}</span>
          </div>
          <div className="set-row">
            <div className="sinfo">
              <div className="st">Delete account</div>
              <div className="ss">Permanently remove your data — this cannot be undone</div>
            </div>
            <button
              className="fr-btn fr-btn-ghost"
              onClick={() => toast('This action requires confirmation')}
            >
              Delete
            </button>
          </div>
        </section>
      </div>
    </div>
  );
};
