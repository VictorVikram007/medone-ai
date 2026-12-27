import React, { useState } from 'react';
import { User, UserRole, View } from '../../types';
import { Icons, IconProps } from '../ui/Icons';
import { Avatar } from '../ui/primitives';
import { roleLabel, treeForRole, viewName } from './Sidebar';
import { useT, type Key } from '../../i18n';

// Phone navigation (shown ≤900px, hidden on desktop by CSS): a bottom tab bar
// with each role's four main screens, plus "More" for everything else in the
// sidebar tree. Items come from the sidebar's tree, so the two never drift.
const PRIMARY: Record<UserRole, { view: View; label: Key }[]> = {
  [UserRole.Patient]: [
    { view: View.PatientDashboard, label: 'nav.home' },
    { view: View.MedChat, label: 'nav.assistant' },
    { view: View.SymptomChecker, label: 'nav.symptoms' },
    { view: View.FindDoctor, label: 'nav.doctors' },
  ],
  [UserRole.Doctor]: [
    { view: View.Dashboard, label: 'nav.home' },
    { view: View.Patients, label: 'nav.patients' },
    { view: View.Consultations, label: 'nav.consults' },
    { view: View.Prescribe, label: 'nav.prescribe' },
  ],
  [UserRole.Pharmacy]: [
    { view: View.PharmacyDashboard, label: 'nav.home' },
    { view: View.Inventory, label: 'nav.stock' },
    { view: View.PrescriptionQueue, label: 'nav.queue' },
    { view: View.Billing, label: 'nav.billing' },
  ],
  [UserRole.Admin]: [
    { view: View.AdminVerifications, label: 'nav.verify' },
    { view: View.Profile, label: 'nav.profile' },
    { view: View.Settings, label: 'nav.settings' },
  ],
};

interface MobileNavProps {
  user: User;
  activeView: View;
  go: (view: View) => void;
  onLogout: () => void;
  switchRole?: boolean;
}

export const MobileNav: React.FC<MobileNavProps> = ({ user, activeView, go, onLogout, switchRole }) => {
  const tr = useT();
  const [moreOpen, setMoreOpen] = useState(false);
  const items = treeForRole(user.role).flatMap((g) => g.items);
  const iconFor = (view: View) => items.find((it) => it.view === view)?.icon ?? 'dashboard';
  const primary = PRIMARY[user.role] ?? PRIMARY[UserRole.Patient];
  const primaryViews = new Set(primary.map((p) => p.view));
  const rest = items.filter((it) => !primaryViews.has(it.view));
  const moreActive = !primaryViews.has(activeView);

  const pick = (view: View) => {
    setMoreOpen(false);
    go(view);
  };

  return (
    <>
      {moreOpen && (
        <div className="mnav-scrim" onClick={() => setMoreOpen(false)}>
          <div className="mnav-sheet" role="dialog" aria-label={tr('nav.more')} onClick={(e) => e.stopPropagation()}>
            <div className="mnav-grab" aria-hidden="true" />
            <div className="mnav-who">
              <Avatar name={user.name} size={40} />
              <div style={{ minWidth: 0 }}>
                <p className="su-name">{user.name}</p>
                <p className="su-role">{tr(roleLabel(user.role))}</p>
              </div>
            </div>
            {rest.map((it) => {
              const I = Icons[it.icon] as React.FC<IconProps>;
              return (
                <button key={it.view} className={`tree-item ${activeView === it.view ? 'active' : ''}`} onClick={() => pick(it.view)}>
                  <I size={18} /> <span>{viewName(it.view, tr)}</span>
                </button>
              );
            })}
            <button className="tree-item" onClick={() => { setMoreOpen(false); onLogout(); }}>
              <Icons.logout size={18} /> <span>{tr(switchRole ? 'nav.switchRole' : 'nav.logout')}</span>
            </button>
          </div>
        </div>
      )}
      <nav className="mnav" aria-label="Main">
        {primary.map(({ view, label }) => {
          const I = Icons[iconFor(view)] as React.FC<IconProps>;
          return (
            <button key={view} className={`mnav-tab ${activeView === view ? 'active' : ''}`} onClick={() => pick(view)}
              aria-current={activeView === view ? 'page' : undefined}>
              <I size={21} />
              <span>{tr(label)}</span>
            </button>
          );
        })}
        <button className={`mnav-tab ${moreActive || moreOpen ? 'active' : ''}`} onClick={() => setMoreOpen((o) => !o)}
          aria-expanded={moreOpen}>
          <Icons.list size={21} />
          <span>{tr('nav.more')}</span>
        </button>
      </nav>
    </>
  );
};
