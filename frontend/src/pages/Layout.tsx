import { ReactNode } from 'react';
export default function Page({ title, ctx, actions, children }: { title: string; ctx?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <>
      <header className="topbar"><h1>{title}</h1>{ctx && <span className="ctx">{ctx}</span>}<span className="grow" />{actions}</header>
      <div className="content">{children}</div>
    </>
  );
}
