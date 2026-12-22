# Start PickForge

Do not run the ZIP directly. Extract it first; it creates a `pickforge` folder.

## Easiest: Docker

Install and open Docker Desktop, then run:

```bash
cd ~/Downloads
unzip pickforge-fullstack-ml.zip
cd pickforge
docker compose up --build
```

Wait until the frontend and backend finish starting, then open:

- App: http://localhost:3000
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

PostgreSQL is exposed on host port `5433` and Redis on `6380`, so they do not
clash with local services already using `5432` or `6379`.

Keep that terminal open while using PickForge. Press `Ctrl+C` to stop it.
To remove the containers afterwards, run:

```bash
docker compose down
```

## Updating without downloading ZIPs again

The ZIP is only for the first install. After this project is pushed to GitHub,
clone it once:

```bash
git clone <your-pickforge-repo-url>
cd pickforge
./scripts/update-and-run.sh
```

For every later update, run only:

```bash
./scripts/update-and-run.sh
```

That pulls the latest code and rebuilds/restarts Docker Compose. The other
zero-download option is deploying it online, so updates happen on the server
and you only open the website link.

## Without Docker

You need Python 3.12 and Node.js 20 or newer.

Extract the ZIP and enter the project:

```bash
cd ~/Downloads
unzip pickforge-fullstack-ml.zip
cd pickforge
```

Install backend dependencies and start FastAPI:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt -r ml/requirements.txt
./scripts/run-backend.sh
```

Leave that terminal running. Open a second terminal in the same `pickforge`
folder and start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.
