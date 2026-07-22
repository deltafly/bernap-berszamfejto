/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Csendesítjük a node_modules build-warning-okat
  experimental: {
    typedRoutes: false,
  },
};

export default nextConfig;
