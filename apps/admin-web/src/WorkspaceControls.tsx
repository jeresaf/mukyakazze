import {createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode} from 'react';

export function TableScroll({label, children}: {label: string; children: ReactNode}) {
  const viewport = useRef<HTMLDivElement>(null);
  const [scrollable, setScrollable] = useState(false);
  // Measure before paint so newly mounted overflow is reachable immediately.
  useLayoutEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const measure = () => setScrollable(element.scrollWidth > element.clientWidth + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (element.firstElementChild) observer.observe(element.firstElementChild);
    measure();
    return () => observer.disconnect();
  }, []);
  return <div ref={viewport} className="table-scroll" tabIndex={scrollable ? 0 : undefined}
    role={scrollable ? 'region' : undefined} aria-label={scrollable ? label : undefined}>{children}</div>;
}

type Confirmation = {title: string; description: string; action: string; dangerous?: boolean};
type Pending = Confirmation & {resolve: (approved: boolean) => void; opener: HTMLElement | null};
const ConfirmationContext = createContext<(options: Confirmation) => Promise<boolean>>(async () => false);
export const useConfirmation = () => useContext(ConfirmationContext);

export function useArchiveConfirmation() {
  const confirm = useConfirmation();
  return (name: string, active: boolean) => confirm({
    title: active ? 'Archive this record?' : 'Restore this record?',
    description: active
      ? `${name} will be removed from active results. Existing references remain in history.`
      : `${name} will return to active results.`,
    action: active ? 'Archive' : 'Restore',
    dangerous: active,
  });
}

export function LoadingStatus({children}: {children: ReactNode}) {
  return <p className="muted" role="status">{children}</p>;
}

export function Confirmations({children}: {children: ReactNode}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const current = useRef<Pending | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const title = useId();
  const description = useId();

  function ask(options: Confirmation) {
    if (current.current) return Promise.resolve(false);
    return new Promise<boolean>(resolve => {
      const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      const request = {...options, resolve, opener};
      current.current = request;
      setPending(request);
    });
  }

  function finish(approved: boolean) {
    const request = current.current;
    if (!request) return;
    current.current = null;
    dialog.current?.close();
    setPending(null);
    if (request.opener?.isConnected) request.opener.focus();
    request.resolve(approved);
  }

  useEffect(() => {
    if (!pending || !dialog.current) return;
    dialog.current.showModal();
    cancel.current?.focus();
  }, [pending]);

  return <ConfirmationContext.Provider value={ask}>
    {children}
    <dialog ref={dialog} className="confirm-dialog" aria-labelledby={title} aria-describedby={description}
      onCancel={event => { event.preventDefault(); finish(false); }}>
      {pending && <>
        <h2 id={title}>{pending.title}</h2>
        <p id={description}>{pending.description}</p>
        <div className="flex flex-wrap gap-2 justify-end mt-5">
          <button ref={cancel} type="button" onClick={() => finish(false)}>Cancel</button>
          <button type="button" className={pending.dangerous ? 'danger' : 'primary'}
            onClick={() => finish(true)}>{pending.action}</button>
        </div>
      </>}
    </dialog>
  </ConfirmationContext.Provider>;
}
