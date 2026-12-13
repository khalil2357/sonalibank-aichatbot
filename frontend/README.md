# Frontend

React 19 + TypeScript + Vite + Tailwind CSS v4.

- `/`: customer chat (floating launcher and panel), in `src/chat/`
- `/admin`: knowledge dashboard, in `src/admin/`

```bash
npm ci
npm run dev      # http://localhost:5173, proxies /api to http://localhost:8000
npm run lint     # oxlint
npm run build    # type-check and production build into dist/
```

See the repository [INSTALL.md](../INSTALL.md) for the full setup.
