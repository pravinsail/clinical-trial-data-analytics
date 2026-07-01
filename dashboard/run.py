"""
Entry point — run with:
  export ANTHROPIC_API_KEY=sk-ant-...
  python3 run.py
Then open http://localhost:8000
"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info",
    )
