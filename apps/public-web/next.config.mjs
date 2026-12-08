const production = process.env.NODE_ENV === 'production';

export default {
  ...(process.env.PUBLIC_WEB_DEMO_BUILD === 'magazine' ? { distDir: '.next-phase08e' } :
    process.env.PUBLIC_WEB_DEMO_BUILD === '1' ? { distDir: '.next-phase08d' } : {}),
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 1 },
  async headers() {
    return [{
      source: '/:path*',
      headers: [
        { key: 'X-Robots-Tag', value: 'noindex, nofollow, noarchive' },
        { key: 'Cache-Control', value: 'no-store' },
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'Referrer-Policy', value: 'no-referrer' },
        { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
        {
          key: 'Content-Security-Policy',
          value: "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'" +
            (production ? '' : " 'unsafe-eval'"),
        },
      ],
    }];
  },
};
