// Generates a static, no-JavaScript HTML copy of the becycle community privacy
// policy, from the same Markdown the app renders.
//
// Why this exists:
//   The in-app policy page is a JS-rendered SPA. That's fine for real browsers,
//   but automated crawlers — notably Meta's App Review, which must be pointed
//   at a public privacy policy (see #514) — do not always execute page scripts.
//   A plain-HTML copy at a stable, static path is guaranteed to be readable.
//
// How it stays in sync:
//   It renders the SAME Markdown (src/content/becycle/community-privacy-policy.md)
//   with the SAME marked parser the app uses, so the static page can't drift
//   from the in-app page. Re-run after editing that Markdown:
//
//       yarn static:privacy
//
// Notes:
//   - Only becycle needs this today: it is the org with the Facebook login /
//     Meta App Review. The output lives under public/becycle/, which Vite copies
//     verbatim into every build (so the static page ships to both orgs — it is
//     becycle's public policy, which is harmless; Belfast simply never links to it).
//   - Runs under plain Node (no Vite), so org identity is not read from VITE_*
//     env; the becycle reference below is specific to this becycle-namespaced file.
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {marked} from 'marked';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..'); // vuejs/

const source = path.join(root, 'src', 'content', 'becycle', 'community-privacy-policy.md');
const out = path.join(root, 'public', 'becycle', 'community-privacy-policy.html');

const markdown = await readFile(source, 'utf8');
let body = marked.parse(markdown); // same call (default options) as RenderedMarkdown
if (body && typeof body.then === 'function') body = await body;

const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Privacy Policy — BECYCLE</title>
  <meta name="description" content="How BECYCLE handles your personal data — the community privacy policy for becycle.uk.">
  <style>
    :root { color-scheme: light dark; }
    * { box-sizing: border-box; }
    body { margin: 0; line-height: 1.6; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; color: #1f2937; background: #ffffff; }
    .site { border-bottom: 1px solid #e5e7eb; padding: 1rem 1.5rem; font-size: .95rem; }
    .site a { color: #2563eb; text-decoration: none; font-weight: 600; }
    main { max-width: 42rem; margin: 0 auto; padding: 2rem 1.5rem 3rem; }
    h1 { font-size: 2rem; margin: 0 0 1rem; }
    h2 { font-size: 1.35rem; margin: 2rem 0 .75rem; }
    p { margin: .85rem 0; }
    ul { padding-left: 1.4rem; }
    li { margin: .3rem 0; }
    a { color: #2563eb; }
    footer { max-width: 42rem; margin: 0 auto; padding: 1rem 1.5rem 2rem; font-size: .85rem; color: #6b7280; border-top: 1px solid #e5e7eb; }
    @media (prefers-color-scheme: dark) {
      body { color: #e5e7eb; background: #0f172a; }
      .site, footer { border-color: #334155; }
      a { color: #60a5fa; }
      footer { color: #94a3b8; }
    }
  </style>
</head>
<body>
  <div class="site"><a href="https://becycle.uk">BECYCLE</a> · Privacy Policy</div>
  <main>
    <article>
${body}
    </article>
  </main>
  <footer>
    This is the static, no-JavaScript copy of our community privacy policy, published so automated
    systems (such as Meta's App Review) can read it without running our web app. The live, in-app
    version is at <a href="https://becycle.uk/privacy-policy/community">becycle.uk/privacy-policy/community</a>.
  </footer>
</body>
</html>
`;

await mkdir(path.dirname(out), {recursive: true});
await writeFile(out, html, 'utf8');
console.log(`Wrote ${path.relative(root, out)} (${html.length} bytes) from ${path.relative(root, source)}`);
