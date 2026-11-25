import { ReactNode } from 'react';
export default function Page({ title, ctx, lede, actions, children }: { title: string; ctx?: ReactNode; lede?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <>
      <header className="topbar">
        <div className="titles"><h1>{title}</h1>{ctx && <div className="ctx">{ctx}</div>}{lede && <p className="lede">{lede}</p>}</div>
        {actions && <div className="actions">{actions}</div>}
      </header>
      <div className="content">{children}</div>
    </>
  );
}
