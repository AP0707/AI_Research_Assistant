# Multi-Agent Research Assistant

This is my final year B.Tech project. The idea is to build a research assistant that takes PDF files and web links as input and generates a structured research report. Instead of using a single LLM call, I have set up a multi-agent pipeline where different agents handle different parts of the task like extracting info, verifying facts, summarizing, and writing the final report.

The backend is built with FastAPI and uses Google Gemini as the language model through the LangChain Google Generative AI library. The agents are orchestrated using LangGraph. The frontend is a React app built with Vite.

## How it works

The pipeline has four agents that run in sequence:

1. Research Agent: reads the uploaded documents and pulls out relevant information using RAG (retrieval augmented generation).
2. Fact Verification Agent: checks the extracted claims against each other and across sources to catch contradictions.
3. Summarizer Agent: takes the verified facts and condenses them into a readable summary.
4. Report Writer Agent: formats everything into a final structured report.

## Tech Stack

Backend: FastAPI, LangGraph, LangChain, langchain-google-genai, LlamaIndex, Qdrant

Frontend: React, Vite

Deployment: Docker and Docker Compose

## Setup

### Step 1: Add your API key

The project uses the Google Gemini API. You need to add your API key to the `.env` file in the root folder of the project. The file already exists, just replace the value:

```
GOOGLE_API_KEY=your_actual_gemini_api_key_here
```

You can get a free API key from Google AI Studio at https://aistudio.google.com/app/apikey

The `.env` file is read by Docker Compose and passed into the backend container automatically. You do not need to copy it anywhere else.

### Step 2: Run with Docker

Make sure Docker Desktop is running, then from the root folder run:

```
docker compose up --build
```

This will build both the backend and frontend images and start the containers.

Backend API will be available at: http://localhost:8000

Frontend will be available at: http://localhost:5173

### Step 3: Without Docker (local development)

If you want to run the backend directly without Docker:

```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Make sure you have the `.env` file in the root directory before running. The backend uses `python-dotenv` to load it.

## API Endpoints

POST /api/upload — upload a PDF file or provide web links

POST /api/research — send a query and trigger the multi-agent pipeline

## Project Structure

```
AI_research_assistant/
    .env                         (your API key goes here)
    docker-compose.yml
    backend/
        app/
            main.py              (FastAPI routes and app setup)
            agents/
                workflow.py      (LangGraph agent pipeline)
        requirements.txt
        Dockerfile
    frontend/
        src/
        Dockerfile
```

## Notes

The `.env` file is listed in `.gitignore` so it will not be pushed to GitHub. If you are cloning this project, create the `.env` file manually and add your own Gemini API key.

The project was tested with Python 3.10 and Node 18.
