# AI Job Matcher & Career Coach

A privacy-first, agentic application to streamline your job search. Using local LLMs, it extracts your professional profile from a resume, matches you with relevant job opportunities, researches the companies, and drafts personalized cover letters—all without sending your personal data to cloud AI providers.

## 🚀 Features

- **Local-First AI**: Powered by **Ollama** (`phi3.5` and `nomic-embed-text`). No OpenAI or cloud API keys required for core processing.
- **Agentic Workflow**: Uses **LangGraph** to orchestrate specialized agents for profiling, job matching, company research, and coaching.
- **Smart PDF Extraction**: Upload your resume as a PDF; the system extracts and structures your skills, seniority, and experience automatically.
- **Tailored Results**: Get ranked job listings with match scores and custom-drafted cover letters for every application.
- **Persistent Sessions**: Full-stack persistence! Your progress is saved to a local file-based store and synced with browser `localStorage`.
- **Search Integration**: Supports Google Search (SerpAPI) and JSearch (RapidAPI) for real-time job listings and company enrichment.

## 🛠️ Tech Stack

- **Backend**: FastAPI, LangChain, LangGraph, Pydantic, ChromaDB.
- **Frontend**: React, Vite, Vanilla CSS (Modern UI).
- **LLM Engine**: Ollama (Running locally on your machine).

## 🏃 Quick Start

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   cd frontend && npm install
   ```

2. **Configure Environment**:
   Copy `.env.example` to `.env` and add your API keys (JSEARCH_RAPIDAPI_KEY, SERPAPI_KEY).

3. **Run Ollama**:
   Ensure Ollama is running with the required models:
   ```bash
   ollama pull phi3.5
   ollama pull nomic-embed-text
   ```

4. **Launch**:
   - Backend: `uvicorn app.main:app --reload --port 8080`
   - Frontend: `cd frontend && npm run dev`

5. **Access**:
   Open http://localhost:5173 in your browser.

## 🔒 Privacy
This project is designed with a "Local-Only" philosophy. Your resume and profile are processed by your local hardware, ensuring your career data never leaves your control.
