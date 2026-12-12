const configuredApiUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
const isDev = process.env.NODE_ENV === 'development';

let parsedApiUrl = null;
if (configuredApiUrl) {
  try {
    parsedApiUrl = new URL(configuredApiUrl);
  } catch {
    throw new Error('NEXT_PUBLIC_API_BASE_URL must be a valid absolute URL.');
  }
}

const apiOrigin = parsedApiUrl ? parsedApiUrl.origin : 'http://127.0.0.1:8000';

function assertProductionApiUrl() {
  if (process.env.NODE_ENV !== 'production') {
    return;
  }
  if (!configuredApiUrl) {
    throw new Error('NEXT_PUBLIC_API_BASE_URL must be configured for production builds.');
  }
  const url = new URL(configuredApiUrl);
  const localDevelopmentHost = ['localhost', '127.0.0.1'].includes(url.hostname);
  if (url.protocol !== 'https:' && !localDevelopmentHost) {
    throw new Error('NEXT_PUBLIC_API_BASE_URL must use HTTPS outside local development.');
  }
}

const scriptSrc = ["'self'", "'unsafe-inline'", ...(isDev ? ["'unsafe-eval'"] : [])];
// Next.js injects inline bootstrap scripts; a nonce-based policy needs middleware.
// 'unsafe-inline' is the documented tradeoff until that lands (review finding F-32).
const connectSrc = ["'self'", 'https:', apiOrigin, ...(isDev ? ['ws:', 'wss:'] : [])];
const imgSrc = ["'self'", 'data:', 'blob:', 'https:', apiOrigin];
const contentSecurityPolicy = [
  "default-src 'self'",
  "base-uri 'self'",
  "object-src 'none'",
  "frame-ancestors 'none'",
  `img-src ${imgSrc.join(' ')}`,
  `connect-src ${connectSrc.join(' ')}`,
  "font-src 'self' data:",
  "style-src 'self' 'unsafe-inline'",
  `script-src ${scriptSrc.join(' ')}`,
].join('; ');

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Playwright (and developers) reach the dev server via 127.0.0.1, which Next 16
  // otherwise blocks as a cross-origin dev resource. Dev-only setting.
  allowedDevOrigins: ['127.0.0.1'],
  // The Django proxy must keep endpoint trailing slashes (`/user/get_csrf_token/`);
  // Next would otherwise 308 them away before the rewrite runs.
  skipTrailingSlashRedirect: true,
  images: {
    remotePatterns: [
      {
        protocol: parsedApiUrl ? parsedApiUrl.protocol.replace(':', '') : 'http',
        hostname: parsedApiUrl ? parsedApiUrl.hostname : '127.0.0.1',
        port: parsedApiUrl ? parsedApiUrl.port : '8000',
        pathname: '/media/**',
      },
    ],
  },
  async headers() {
    assertProductionApiUrl();
    return [
      {
        source: '/(.*)',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
          { key: 'Strict-Transport-Security', value: 'max-age=31536000; includeSubDomains' },
          { key: 'Content-Security-Policy', value: contentSecurityPolicy },
        ],
      },
    ];
  },
};

export default nextConfig;
