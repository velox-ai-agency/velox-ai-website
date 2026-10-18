/**
 * Cloudflare Worker for Velox AI Frontend
 * Serves static files from the built frontend
 */

const ASSET_DIR = '/home/ubuntu/velox-ai/frontend/dist';

export default {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;

    // Map paths to files
    let filePath: string;
    if (path === '/' || path === '/index.html') {
      filePath = `${ASSET_DIR}/index.html`;
    } else if (path.startsWith('/assets/')) {
      filePath = `${ASSET_DIR}${path}`;
    } else if (path === '/vite.svg') {
      filePath = `${ASSET_DIR}/vite.svg`;
    } else {
      // SPA fallback
      filePath = `${ASSET_DIR}/index.html`;
    }

    try {
      const file = await Deno.readFile(filePath);
      const contentType = getContentType(filePath);

      return new Response(file, {
        headers: {
          'Content-Type': contentType,
          'Cache-Control': 'public, max-age=31536000, immutable',
        },
      });
    } catch (e) {
      return new Response('Not Found', { status: 404 });
    }
  },
};

function getContentType(filePath: string): string {
  if (filePath.endsWith('.html')) return 'text/html; charset=utf-8';
  if (filePath.endsWith('.js')) return 'application/javascript; charset=utf-8';
  if (filePath.endsWith('.css')) return 'text/css; charset=utf-8';
  if (filePath.endsWith('.svg')) return 'image/svg+xml';
  if (filePath.endsWith('.png')) return 'image/png';
  if (filePath.endsWith('.jpg') || filePath.endsWith('.jpeg')) return 'image/jpeg';
  if (filePath.endsWith('.json')) return 'application/json; charset=utf-8';
  return 'application/octet-stream';
}
