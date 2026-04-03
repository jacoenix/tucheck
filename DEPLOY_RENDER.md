# Deploy TUcheck on Render

## 1. Local git setup

```bash
cd /Users/goschl/.openclaw/workspace/projects/juror-matcher-paircheck
git init
git branch -M main
git remote add origin https://github.com/jacoenix/tucheck.git
git add .
git commit -m "Prepare TUcheck for Render deployment"
git push -u origin main
```

If the remote already exists, use:

```bash
git remote set-url origin https://github.com/jacoenix/tucheck.git
```

## 2. Create the Render service

- Open Render
- New + → Blueprint or Web Service
- Connect the GitHub repo `jacoenix/tucheck`
- Render should detect `render.yaml`
- If you configure it manually, use the commands below

## Manual Render commands

Build Command:

```bash
pip install -r requirements.txt
```

Start Command:

```bash
gunicorn --bind 0.0.0.0:$PORT 'juror_paircheck.web:create_app()'
```

## 3. Set environment variables

Set these in Render:

- `BASIC_AUTH_USER` = your username
- `BASIC_AUTH_PASSWORD` = your strong password

## 4. Notes

- App uses Basic Auth when both env vars are set
- If env vars are missing, auth is disabled
- Render free/hobby may sleep or be slow on cold start
- Some requests can still take longer because reposiTUm lookups are external

## 5. Local production-like test

```bash
cd /Users/goschl/.openclaw/workspace/projects/juror-matcher-paircheck
. .venv/bin/activate
pip install -e .
gunicorn --bind 0.0.0.0:5050 'juror_paircheck.web:create_app()'
```
