import React from 'react';
import { Logo } from '../ui/Logo';
import { ScreenSearch } from './ScreenSearch';
import { UserButton } from '@clerk/react';
import { User, UserRole, View, VideoCallNotification } from '../../types';
import { useT } from '../../i18n';
import { viewName } from './Sidebar';
import { languages } from '../../data/translations';
import { Icons } from '../ui/Icons';
import { NotificationBell } from '../NotificationBell';

interface TopbarProps {
  user: User;
  activeView: View;
  go: (view: View) => void;
  language: string;
  setLanguage: (code: string) => void;
  onAcceptCall: (notification: VideoCallNotification) => void;
  onDeclineCall: (notificationId: string) => void;
}

// Where the bell leads for roles without live call alerts.
const INBOX: Partial<Record<UserRole, View>> = {
  [UserRole.Patient]: View.Messages,
  [UserRole.Pharmacy]: View.PrescriptionQueue,
  [UserRole.Admin]: View.AdminVerifications,
};

// Web-dashboard topbar: a glass search pill on the left (the brand moved to
// the sidebar), language + notifications + account on the right.
export const Topbar: React.FC<TopbarProps> = ({ user, activeView, go, language, setLanguage, onAcceptCall, onDeclineCall }) => {
  const tr = useT();
  return (
    <header className="topbar">
      {/* Phone only (CSS): brand mark + current screen, in place of the search pill. */}
      <div className="tb-title">
        <Logo size={28} />
        <span>{viewName(activeView, tr) ?? 'Medone AI'}</span>
      </div>
      <ScreenSearch role={user.role} go={go} />
      <div className="topbar-right" style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 14 }}>
        {/* Language: persists (localStorage) and is sent to the AI so replies
            come back in the same language. */}
        <div className="tb-lang" title="Language">
          <Icons.globe size={15} />
          <select
            className="fr-select"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
          >
            {languages.map((l) => (
              <option key={l.code} value={l.code}>{l.nativeName}</option>
            ))}
          </select>
        </div>
        {/* Doctors receive incoming-call notifications here (NotificationContext → VideoCall route). */}
        {user.role === UserRole.Doctor ? (
          <NotificationBell onAcceptCall={onAcceptCall} onDeclineCall={onDeclineCall} />
        ) : (
          <button className="fr-icon-btn" title={viewName(INBOX[user.role] ?? View.Messages, tr)}
            aria-label={viewName(INBOX[user.role] ?? View.Messages, tr)}
            onClick={() => go(INBOX[user.role] ?? View.Messages)}>
            <Icons.bell size={17} />
          </button>
        )}
        {/* Clerk account menu / sign-out (identity provider). afterSignOutUrl
            is configured on <ClerkProvider>. */}
        <UserButton />
      </div>
    </header>
  );
};
