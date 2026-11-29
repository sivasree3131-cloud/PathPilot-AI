# PathPilot AI
Your Career. Your Skills. Your Next Move.

Premium AI career development MVP using React, FastAPI, SQLite and Google Gemini.

## Run on Windows

### Backend
Open PowerShell in `backend`:
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Add your Gemini API key to `backend/.env` (never share or upload it), then:
```powershell
uvicorn app.main:app --reload --port 8001
```
API docs: http://127.0.0.1:8001/docs

### Frontend
Open a second terminal in `frontend`:
```powershell
npm install
npm run dev
```
Open http://localhost:5173

If no Gemini key is configured, the roadmap endpoint returns a clearly labelled demo fallback. Career Twin figures are illustrative estimates, not job predictions.

## Demo Video

Watch the PathPilot AI project demonstration:

[Click here to watch the Demo Video](https://drive.google.com/file/d/1LUBzIsajUrTt2SiRmSiatpKnd1hYlvSI/view?usp=sharing)
