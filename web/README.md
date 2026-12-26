# web

Reviewer screen for DisputeDesk: plain TypeScript built with Vite, HTML and CSS, with no UI framework (Step 4).
It renders data from the API and sends button clicks; every rule is enforced by the API.
The clickable design to build from is `../prototype/crm/index.html`.

```bash
npm install
npm run dev        # http://localhost:5173, API calls to /api are proxied to 127.0.0.1:8000
npm run typecheck
npm run build      # static files in dist/, hosted as a Render static site
```
