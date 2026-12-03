"""Hugging Face Space entry point (Gradio SDK) for the MCP agent demo.

Serves the FastAPI API (/health, /ask) on port 7860, with a small Gradio page at /
so the Space has a home screen.
"""
import os

# Hugging Face turns on Gradio's server-side rendering, which starts a Node server
# that grabs port 7860 before our API can. This app doesn't need SSR, so switch it off.
os.environ["GRADIO_SSR_MODE"] = "false"

import gradio as gr
import uvicorn

# ZeroGPU Spaces expect at least one @spaces.GPU function. This app runs on CPU
# (the LLM runs on Groq), so this one only exists to satisfy that check.
try:
    import spaces

    @spaces.GPU
    def _gpu_check():
        return "ok"
except ImportError:  # running locally without the `spaces` package
    pass

from mcp_agent_api import app as api

with gr.Blocks(title="MCP Agent API") as ui:
    gr.Markdown(
        "## MCP Agent API\n"
        "An OpenAI Agents SDK agent on Groq that uses three MCP servers as tools: a RAG "
        "server over company documents, DuckDuckGo web search, and weather (Open-Meteo). Try it on "
        "[anjalik112.github.io](https://anjalik112.github.io/#lab-mcp).\n\n"
        "- `POST /ask` with `{\"question\": \"...\"}` returns the answer and every MCP tool call\n"
        "- `GET /health` shows which MCP servers are connected\n"
        "- Interactive API docs: [/docs](/docs)"
    )

app = gr.mount_gradio_app(api, ui, path="/", ssr_mode=False)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 7860)))
