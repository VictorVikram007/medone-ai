import React, { useEffect, useState } from 'react';
import { apiFetch } from '../../services/api';
import { ChatMessage, MessageThread } from '../MessageThread';

interface Doc { id: number; name: string; speciality: string; city: string }

const unwrap = <T,>(d: unknown): T[] => (Array.isArray(d) ? d : ((d as any)?.results ?? [])) as T[];

// Patient side of doctor messaging: doctors who already wrote first, plus a
// picker to start a thread with any approved doctor.
export const PatientMessages: React.FC = () => {
  const [doctors, setDoctors] = useState<Doc[]>([]);
  const [threads, setThreads] = useState<Doc[]>([]);
  const [active, setActive] = useState<number | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([apiFetch<ChatMessage[]>('/messages/'), apiFetch('/doctors/')])
      .then(([msgs, docs]) => {
        const all = unwrap<Doc>(docs);
        setDoctors(all);
        const seen = [...new Set([...msgs].reverse().map((m) => m.doctor))];
        const list = seen.map((id) => all.find((d) => d.id === id) ?? { id, name: msgs.find((m) => m.doctor === id)!.doctorName, speciality: '', city: '' });
        setThreads(list);
        if (list.length) setActive(list[0].id);
      })
      .catch(() => setError('Could not load messages.'));
  }, []);

  const pick = (id: number) => {
    if (!threads.some((d) => d.id === id)) {
      const d = doctors.find((x) => x.id === id);
      if (d) setThreads([d, ...threads]);
    }
    setActive(id);
  };
  const current = threads.find((d) => d.id === active);

  return (
    <div className="content-inner fade-up" style={{ maxWidth: 760, display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div>
        <h1 className="fr-greet" style={{ fontSize: 30 }}>Messages</h1>
        <p className="fr-meta">Chat with your doctor. For an emergency, call 108 instead of messaging.</p>
      </div>
      {error && <p className="fr-meta" role="alert">{error}</p>}

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        {threads.map((d) => (
          <button key={d.id} className={`btn ${d.id === active ? 'fr-btn-ink' : 'btn-ghost'}`} onClick={() => setActive(d.id)}>
            {d.name}
          </button>
        ))}
        <select
          className="fr-field"
          style={{ maxWidth: 260 }}
          value=""
          onChange={(e) => e.target.value && pick(Number(e.target.value))}
          aria-label="Message a new doctor"
        >
          <option value="">+ Message a doctor…</option>
          {doctors.map((d) => (
            <option key={d.id} value={d.id}>{d.name} · {d.speciality}, {d.city}</option>
          ))}
        </select>
      </div>

      <div className="fr-glass">
        {current ? (
          <>
            <p className="fr-label" style={{ marginBottom: 10 }}>
              {current.name}{current.speciality ? ` · ${current.speciality}` : ''}
            </p>
            <MessageThread key={current.id} me="patient" filter={`doctor=${current.id}`} target={{ doctor: current.id }} />
          </>
        ) : (
          <p className="fr-meta">No conversations yet. Pick a doctor above to start one.</p>
        )}
      </div>
    </div>
  );
};
