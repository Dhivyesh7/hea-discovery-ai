# Deployment

The app is one ASGI service (`api.app:app`) that serves both the JSON API and the static frontend. Trained models (`models/`) and the processed dataset (`data/processed/`) are committed, so a deployment does not need to retrain. Allow ~1 GB RAM.

## Local

```bash
pip install -r requirements.txt
uvicorn api.app:app --host 0.0.0.0 --port 8000
```

## Docker

```bash
docker build -t hea-discovery-ai .
docker run -p 8000:8000 hea-discovery-ai
```

## GitHub + Render (recommended free/low-cost path)

1. Push the repository to GitHub (`git init && git add . && git commit -m "HEA Discovery AI" && git remote add origin … && git push -u origin main`).
2. On render.com: *New → Blueprint*, select the repository. `render.yaml` builds the Dockerfile and checks `/api/health`.
3. Use a plan with ≥ 1 GB RAM. Keep `WEB_CONCURRENCY=1` unless you have more memory (each worker loads all models).

## Railway / Heroku-style platforms

The `Procfile` runs `uvicorn api.app:app --host 0.0.0.0 --port $PORT`. Railway also detects the Dockerfile automatically.

## Hugging Face Spaces (Docker Space)

Create a Docker Space, push this repository, and set the app port to 8000 (or set `PORT=7860` as a Space variable; the Dockerfile honours `$PORT`).

## Serving the frontend separately (optional)

`frontend/` is static. To host it on GitHub Pages or Netlify, set `window.HEA_API_BASE = "https://your-api-host"` in a small script tag before `app.js` in `index.html`. CORS is enabled on the API.

## Continuous integration

`.github/workflows/ci.yml` installs `requirements-dev.txt` and runs `pytest` on every push.

## Version pinning

Models are pickled with scikit-learn 1.9.1, which `requirements.txt` pins. If you change the scikit-learn version, retrain with `python scripts/train_models.py --fast` (about one hour on two CPU cores) so the pickles match.
