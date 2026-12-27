import React, { useEffect, useRef, useState } from 'react';
import { apiFetch } from '../services/api';
import { Icons } from './ui/Icons';

export interface ChatMessage {
  id: number;
  patient: number;
  doctor: number;
  doctorName: string;
  patientName: string;
  senderRole: 'doctor' | 'patient';
  body: string;
  createdAt: string;
}

// One doctor<->patient thread. `filter` selects it (patient=ID for doctors,
// doctor=ID for patients); `target` is what a new message is addressed to.
// ponytail: 5 s polling; switch to RTM push if threads get busy.
export const MessageThread: React.FC<{
  me: 'doctor' | 'patient';
  filter: string;
  target: Record<string, number | string>;
}> = ({ me, filter, target }) => {
  const [msgs, setMsgs] = useState<ChatMessage[] | null>(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  const load = () =>
    apiFetch<ChatMessage[]>(`/messages/?${filter}`)
      .then((m) => { setMsgs(m); setError(''); })
      .catch(() => setError('Could not load messages.'));

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [filter]);

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'nearest' }); }, [msgs?.length]);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    const body = text.trim();
    if (!body || sending) return;
    setSending(true);
    try {
      await apiFetch('/messages/', { method: 'POST', body: { ...target, body } });
      setText('');
      await load();
    } catch {
      setError('Message not sent. Check the connection and try again.');
    } finally {
      setSending(false);
    }
  };

  const time = (iso: string) =>
    new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 320, overflowY: 'auto', paddingRight: 4 }}>
        {msgs === null && !error && <p className="fr-meta">Loading messages…</p>}
        {msgs?.length === 0 && <p className="fr-meta">No messages yet. Say hello.</p>}
        {msgs?.map((m) => {
          const mine = m.senderRole === me;
          return (
            <div key={m.id} className={mine ? 'fr-bubble-me' : 'fr-bubble-ai'} style={{ alignSelf: mine ? 'flex-end' : 'flex-start', maxWidth: '80%' }}>
              <p style={{ whiteSpace: 'pre-wrap' }}>{m.body}</p>
              <p style={{ fontSize: 11, opacity: 0.65, marginTop: 4 }}>{time(m.createdAt)}</p>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
      {error && <p className="fr-meta" role="alert">{error}</p>}
      <form onSubmit={send} style={{ display: 'flex', gap: 8 }}>
        <input
          className="fr-field"
          style={{ flex: 1 }}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Type a message…"
          aria-label="Message"
          maxLength={2000}
        />
        <button className="btn fr-btn-ink" type="submit" disabled={!text.trim() || sending} aria-label="Send">
          <Icons.send size={15} />
        </button>
      </form>
    </div>
  );
};
