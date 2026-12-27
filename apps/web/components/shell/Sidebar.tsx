import React from 'react';
import { User, UserRole, View, VIEW_LABELS } from '../../types';
import { Icons, IconProps } from '../ui/Icons';
import { Avatar } from '../ui/primitives';
import { Logo } from '../ui/Logo';
import { useT, VIEW_KEY, type Key } from '../../i18n';

// Translated screen name; screens without a key keep their English label.
export const viewName = (view: View, tr: (k: Key) => string): string => {
  const key = VIEW_KEY[view];
  return key ? tr(key) : VIEW_LABELS[view];
};

// Nav labels come from VIEW_LABELS (types.ts) — same source the Topbar
// breadcrumb reads, so the two can never drift.
interface TreeItem {
  view: View;
  icon: keyof typeof Icons;
}
interface TreeGroup {
  group: Key;
  items: TreeItem[];
}

// Role-aware navigation trees, mapped to the existing View enum.
const ACCOUNT: TreeGroup = {
  group: 'grp.account',
  items: [
    { view: View.Profile, icon: 'user' },
    { view: View.Settings, icon: 'settings' },
  ],
};

const PATIENT_TREE: TreeGroup[] = [
  { group: 'grp.overview', items: [{ view: View.PatientDashboard, icon: 'dashboard' }] },
  {
    group: 'grp.care',
    items: [
      { view: View.MedChat, icon: 'chat' },
      { view: View.SymptomChecker, icon: 'stethoscope' },
      { view: View.RiskScreener, icon: 'activity' },
      { view: View.PainLocator, icon: 'pin' },
      { view: View.FindDoctor, icon: 'search' },
      { view: View.Messages, icon: 'message' },
    ],
  },
  { group: 'grp.myHealth', items: [{ view: View.HealthRecords, icon: 'records' }] },
  ACCOUNT,
];

const DOCTOR_TREE: TreeGroup[] = [
  { group: 'grp.overview', items: [{ view: View.Dashboard, icon: 'dashboard' }] },
  {
    group: 'grp.clinic',
    items: [
      { view: View.Patients, icon: 'user' },
      { view: View.Consultations, icon: 'calendar' },
      { view: View.Prescribe, icon: 'pill' },
      { view: View.PainReports, icon: 'pin' },
      { view: View.Search, icon: 'search' },
    ],
  },
  ACCOUNT,
];

const PHARMACY_TREE: TreeGroup[] = [
  { group: 'grp.overview', items: [{ view: View.PharmacyDashboard, icon: 'dashboard' }] },
  {
    group: 'grp.pharmacy',
    items: [
      { view: View.Inventory, icon: 'pill' },
      { view: View.PrescriptionQueue, icon: 'records' },
      { view: View.Billing, icon: 'doc' },
    ],
  },
  ACCOUNT,
];

const ADMIN_TREE: TreeGroup[] = [
  {
    group: 'grp.administration',
    items: [{ view: View.AdminVerifications, icon: 'shield' }],
  },
  ACCOUNT,
];

export const treeForRole = (role: UserRole): TreeGroup[] => {
  switch (role) {
    case UserRole.Doctor: return DOCTOR_TREE;
    case UserRole.Pharmacy: return PHARMACY_TREE;
    case UserRole.Admin: return ADMIN_TREE;
    case UserRole.Patient:
    default: return PATIENT_TREE;
  }
};

export const roleLabel = (role: UserRole): Key => {
  switch (role) {
    case UserRole.Doctor: return 'role.clinician';
    case UserRole.Pharmacy: return 'role.pharmacy';
    case UserRole.Admin: return 'role.administrator';
    case UserRole.Patient:
    default: return 'role.patient';
  }
};

interface SidebarProps {
  user: User;
  activeView: View;
  go: (view: View) => void;
  onLogout: () => void;
  switchRole?: boolean; // demo mode: the logout button switches role instead
}

// Web-dashboard sidebar: brand at the top, flat uppercase group labels (no
// collapse chrome), and the signed-in user as a glass card pinned to the
// bottom. The card body opens Profile; the trailing icon signs out.
export const Sidebar: React.FC<SidebarProps> = ({ user, activeView, go, onLogout, switchRole }) => {
  const tree = treeForRole(user.role);
  const tr = useT();

  return (
    <aside className="side">
      <div className="side-logo">
        <Logo size={30} />
        <span className="word">Medone AI</span>
      </div>

      <div className="side-tree">
        {tree.map(grp => (
          <div className="tree-group" key={grp.group}>
            <p className="fr-label" style={{ margin: '0 0 8px 12px' }}>{tr(grp.group)}</p>
            {grp.items.map(it => {
              const I = Icons[it.icon] as React.FC<IconProps>;
              return (
                <button
                  key={it.view}
                  className={`tree-item ${activeView === it.view ? 'active' : ''}`}
                  onClick={() => go(it.view)}
                >
                  <I size={16} /> <span>{viewName(it.view, tr)}</span>
                </button>
              );
            })}
            <div style={{ height: 18 }} />
          </div>
        ))}
      </div>

      <div className="side-foot">
        <div className="side-user" role="button" tabIndex={0} title="Profile"
          onClick={() => go(View.Profile)}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') go(View.Profile); }}
        >
          <Avatar name={user.name} size={38} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <p className="su-name">{user.name}</p>
            <p className="su-role">{tr(roleLabel(user.role))}</p>
          </div>
        </div>
        <button className="tree-item" onClick={onLogout}>
          <Icons.logout size={16} /> <span>{tr(switchRole ? 'nav.switchRole' : 'nav.logout')}</span>
        </button>
      </div>
    </aside>
  );
};
