# PickForge deployment (no more ZIP updates)

Binary assets are handled for GitHub snapshot pushes: frontend builds fetch
portrait/map PNGs from the Brawlify CDN using `frontend/scripts/asset-manifest.json`,
and the backend Docker image decodes model artifacts from `data/artifacts-encoded/*.b64`.

Goal: rookie opens one website link. Muse edits code, pushes to GitHub, and
hosting redeploys automatically.

## One-time setup

1. Connect GitHub to Muse and create/select a `pickforge` repository.
2. Muse pushes this project to that repository.
3. On Render, create a Blueprint from the repository. `render.yaml` creates:
   - `pickforge-api` (FastAPI + ML model, Docker)
   - `pickforge-db` (PostgreSQL)
   - `pickforge-cache` (Redis/Key Value)
4. On Vercel, import the same GitHub repository:
   - Root Directory: `frontend`
   - Framework: Next.js
   - Environment variable: `NEXT_PUBLIC_API_BASE_URL=https://<render-api-url>`
5. In Render, set `CORS_ORIGINS=https://<vercel-frontend-url>` and redeploy API.
6. Open the Vercel URL. Future changes: Muse pushes to GitHub; Render/Vercel
   redeploy automatically; rookie refreshes the same link.

## Local fallback

Clone once, then update with:

```bash
./scripts/update-and-run.sh
```
