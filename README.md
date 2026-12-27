# Northstar Hospital Command Center

A lightweight Python and SQLite demo for hospital operations teams. The dashboard presents aggregate bed, patient-flow, staffing, and unit-capacity signals, with a patient lookup limited to clearly labeled synthetic demo records. Four role-based agents create advisory operational recommendations, which remain pending until a supervisor reviews them.

## Run locally

```bash
python3 server.py
```

Open [http://localhost:8000](http://localhost:8000). The SQLite database is created as `command_center.db` on first launch. Set `PORT` or `HOSPITAL_DB` to override the defaults.

Use the header search to find synthetic demo records by demo ID, unit, or operational status.

## Free hosted preview

The included `render.yaml` can be used to deploy a free Render web service. Push this project to GitHub, then in Render choose **New → Blueprint** and connect the repository. Render will use `/api/health` for service health checks. Free instances can sleep while idle and have ephemeral storage: the SQLite demo data can reset after restarts or redeploys. The free setup is for preview use, not guaranteed 24/7 availability or durable records.

## Optional LLM connection

Agents use the local demo recommendations when no key is configured. To connect an OpenAI-compatible chat-completions endpoint, set:

```bash
export LLM_API_KEY="your-key"
export LLM_BASE_URL="https://api.openai.com/v1" # optional
export LLM_MODEL="gpt-4o-mini"                  # optional
python3 server.py
```

The app sends only aggregate operational metrics to that endpoint. Provider failures fall back to local demo recommendations. Do not connect real patient identifiers or protected health information to this demo.

## Safety and scope

This is a non-production demonstration, not a clinical system. Example metrics and patient-search cases are synthetic; no real patient records are stored. Generated suggestions are operational decision support only. The application does not diagnose, triage, prescribe, assign care, or execute recommendations; supervisor review is required. Add authentication, authorization, audit controls, secure deployment, validated data integrations, and privacy/compliance review before any real-world use.
