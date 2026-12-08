import Head from 'next/head';
import { useRouter } from 'next/router';
import { useEffect, useRef, type ReactNode } from 'react';

const navigation = [
  { href: '/events', label: 'Events' },
  { href: '/calendar', label: 'Calendar' },
  { href: '/magazine', label: 'Magazine' },
  { href: '/about', label: 'About' },
  { href: '/contact', label: 'Contact' },
];

function Header() {
  const { pathname } = useRouter();
  const menu = useRef<HTMLDetailsElement>(null);
  const links = navigation.map(({ href, label }) => (
    <a key={href} href={href} aria-current={pathname === href || (href === '/magazine' && pathname.startsWith('/magazine/')) ? 'page' : undefined}>{label}</a>
  ));
  return <header className="site-header">
    <a className="skip" href="#main">Skip to content</a>
    <div className="wrap header-inner">
      <a className="wordmark" href="/">MUKYAKAZZE<span aria-hidden="true">.</span></a>
      <nav aria-label="Main" className="desktop-nav">{links}</nav>
      <details className="mobile-nav" ref={menu} onKeyDown={event => {
        if (event.key === 'Escape' && menu.current?.open) {
          menu.current.open = false;
          menu.current.querySelector('summary')?.focus();
        }
      }}>
        <summary>Menu</summary>
        <nav aria-label="Main">{links}</nav>
      </details>
    </div>
  </header>;
}

function Footer() {
  return <footer className="site-footer">
    <div className="wrap footer-inner">
      <div><a className="wordmark" href="/">MUKYAKAZZE<span aria-hidden="true">.</span></a>
        <p>Kampala events and culture</p></div>
      <nav aria-label="Footer">{navigation.map(link =>
        <a key={link.href} href={link.href}>{link.label}</a>)}</nav>
      <p className="prototype-note">Prototype · All event listings are fictional.</p>
    </div>
  </footer>;
}

export function Layout({ children }: { children: ReactNode }) {
  useEffect(() => {
    function resetMenu() {
      const menu = document.querySelector<HTMLDetailsElement>('.mobile-nav');
      if (menu) menu.open = false;
    }
    window.addEventListener('pageshow', resetMenu);
    return () => window.removeEventListener('pageshow', resetMenu);
  }, []);
  return <>
    <Head><title>MUKYAKAZZE</title><meta name="robots" content="noindex, nofollow, noarchive" /></Head>
    <Header />
    <main id="main" tabIndex={-1}>{children}</main>
    <Footer />
  </>;
}

export function Meta({ title, description }: { title: string; description?: string }) {
  return <Head>
    <title>{title} | MUKYAKAZZE</title>
    {description && <meta key="description" name="description" content={description} />}
  </Head>;
}
