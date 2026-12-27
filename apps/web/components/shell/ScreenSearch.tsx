import React, { useEffect, useRef, useState } from 'react';
import { UserRole, View, VIEW_LABELS } from '../../types';
import { Icons, IconProps } from '../ui/Icons';
import { useT } from '../../i18n';
import { treeForRole, viewName } from './Sidebar';

// Everyday words people type that are not in the screen's name.
const ALSO: Partial<Record<View, string>> = {
  [View.HealthRecords]: 'meds medicines medications labs results tests allergies history',
  [View.FindDoctor]: 'hospital clinic map video call appointment book',
  [View.SymptomChecker]: 'fever cough headache triage sick',
  [View.MedChat]: 'assistant x-ray xray cough ask',
  [View.RiskScreener]: 'heart kidney lung liver diabetes disease',
  [View.PainLocator]: 'body hurt',
  [View.Profile]: 'account name height weight blood pressure bmi',
  [View.Settings]: 'language notifications',
  [View.Inventory]: 'stock medicines',
  [View.Billing]: 'sale invoice payment',
};

// Topbar search: jumps to any screen this role can open. Matches the
// translated name, the English name and the everyday words above.
export const ScreenSearch: React.FC<{ role: UserRole; go: (view: View) => void }> = ({ role, go }) => {
  const tr = useT();
  const [q, setQ] = useState('');
  const [picked, setPicked] = useState(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const needle = q.trim().toLowerCase();
  const hits = !needle ? [] : treeForRole(role).flatMap((g) => g.items).filter(({ view }) =>
    // Leading space: match the start of a word, not letters inside one.
    ` ${viewName(view, tr)} ${VIEW_LABELS[view]} ${ALSO[view] ?? ''}`.toLowerCase().includes(` ${needle}`));

  const open = (view: View) => {
    setQ('');
    input.current?.blur();
    go(view);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { setQ(''); input.current?.blur(); }
    else if (e.key === 'Enter' && hits[picked]) open(hits[picked].view);
    else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && hits.length) {
      e.preventDefault();
      setPicked((i) => (i + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length);
    }
  };

  return (
    <div className="tb-find" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setQ(''); }}>
      <div className="tb-pill">
        <Icons.search size={16} />
        <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setPicked(0); }} onKeyDown={onKeyDown}
          placeholder={tr('shell.searchPlaceholder')} aria-label={tr('nav.search')} />
        <span className="tb-kbd">Ctrl K</span>
      </div>
      {needle && (
        <div className="tb-results">
          {hits.map(({ view, icon }, i) => {
            const I = Icons[icon] as React.FC<IconProps>;
            return (
              <button key={view} className={`tree-item ${i === picked ? 'active' : ''}`} onClick={() => open(view)}>
                <I size={17} /> <span>{viewName(view, tr)}</span>
              </button>
            );
          })}
          {!hits.length && <p role="status">{tr('shell.noMatch')}</p>}
        </div>
      )}
    </div>
  );
};
