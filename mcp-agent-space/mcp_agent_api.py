"""Live API for the MCP agent demo.

One agent (OpenAI Agents SDK, running on Groq) uses seven MCP servers as its tools,
each started as its own process and spoken to over stdio:

  docs-rag    this repo's RAG server (rag_server.py): search_docs, list_sources
  duckduckgo  duckduckgo-mcp-server: search, fetch_content
  weather     mcp-weather-server (Open-Meteo, no API key) with a better place lookup:
              current weather, forecast for a date range, air quality
  currency    servers/currency_server.py (written for this demo, ECB rates, no key)
  holidays    servers/holidays_server.py (written for this demo, offline India holidays)
  time        mcp-server-time (official MCP reference server): time zones
  wikipedia   wikipedia-mcp: article search and short, question-focused summaries

Only the tools each answer needs are exposed (tool_filter), because every tool's schema
is sent with every request and Groq's free tier limits tokens per minute.

POST /ask {"question": "..."} returns the answer plus a trace of every MCP tool call
the agent made (server, tool, arguments, result, time), so the page can show which
server the agent chose and why.
"""

from __future__ import annotations

import asyncio
import contextvars
import copy
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from mcp.types import CallToolResult, TextContent
from openai import APIStatusError, AsyncOpenAI, RateLimitError
from openai.types.shared import Reasoning
from pydantic import BaseModel, Field

from agents import (
    Agent,
    ModelSettings,
    OpenAIChatCompletionsModel,
    Runner,
    set_tracing_disabled,
)
from agents.exceptions import MaxTurnsExceeded
from agents.mcp import MCPServerStdio

set_tracing_disabled(True)  # the SDK's built-in tracing uploads to OpenAI

HERE = Path(__file__).resolve().parent
GROQ_MODEL = os.getenv("AGENT_MODEL", "openai/gpt-oss-120b")
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "40"))
MAX_TURNS = int(os.getenv("MAX_TURNS", "8"))
RUN_TIMEOUT_S = float(os.getenv("RUN_TIMEOUT_S", "90"))
TOOL_OUTPUT_CHARS = int(os.getenv("TOOL_OUTPUT_CHARS", "3500"))  # keeps prompts inside Groq's free token limit
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS", "https://anjalik112.github.io,http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if o.strip()
]

INSTRUCTIONS = """You are a research assistant with three kinds of MCP tools. Pick the right one:
- search_docs / list_sources (docs-rag server): the company handbook, the IT security
  and travel policies, the benefits guide and the Ledgerly product FAQ. For ANY question
  about policies, leave, hours, laptops, travel, benefits, people, company rules or the
  Ledgerly product, call search_docs first and answer only from the returned chunks,
  citing file and section like [company_handbook.md › Leave policy]. If search_docs
  returns nothing, say the documents don't contain it; never guess.
- search / fetch_content (duckduckgo server): live facts from the web (news, latest
  versions, prices, anything after your training). Cite the page you used.
- search_wikipedia / summarize_article_for_query (wikipedia server): stable background
  facts (history, definitions, people, places). Use duckduckgo instead for anything
  recent. Cite the article title.
- convert_currency (currency server): convert an amount between currencies (INR, USD,
  GBP, EUR, SGD, AED...) at the latest ECB rate; say the rate's date.
- get_current_time / convert_time (time server): the time now in a place, or a time
  converted between zones. Use IANA names like Asia/Kolkata, Europe/London.
- public_holidays (holidays server): India's public holidays between two dates; add a
  state code (GA Goa, MH Maharashtra, KA Karnataka...) for state holidays.
- get_current_weather / get_weather_byDateTimeRange / get_air_quality (weather server,
  Open-Meteo): weather now, a forecast for given dates (YYYY-MM-DD, up to about 16 days
  ahead), or air quality for a city. Give temperatures in °C. Always pass the place as
  "town, state, country" (e.g. "Manali, Himachal Pradesh, India"; for Goa use
  "Goa, India"), because many towns share a name. Say which place the result is for.
Use as few tool calls as needed. Answer in plain text (no tables, no LaTeX), briefly,
in the same language as the question."""

# Each request's tool calls are collected here by the servers below.
_trace: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar("trace", default=None)


def _text_of(result: CallToolResult) -> str:
    parts = [c.text for c in result.content if isinstance(c, TextContent)]
    if not parts and result.structuredContent is not None:
        parts = [json.dumps(result.structuredContent)]
    return "\n".join(parts)


DESCRIPTION_CHARS = 200


def _short(description: str | None) -> str:
    first = (description or "").strip().split("\n\n")[0]
    first = " ".join(first.split())
    return first if len(first) <= DESCRIPTION_CHARS else first[: DESCRIPTION_CHARS - 1].rstrip() + "…"


class TracedMCPServer(MCPServerStdio):
    """An MCP stdio server that records every tool call and trims long results.

    hidden_args are removed from the tool schemas the model sees and from any call,
    so the model can't switch those options on.
    """

    def __init__(self, *args: Any, hidden_args: tuple[str, ...] = (), **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.hidden_args = hidden_args

    async def list_tools(self, run_context=None, agent=None):
        tools = await super().list_tools(run_context, agent)
        cleaned = []
        for tool in tools:
            tool = copy.deepcopy(tool)
            # Every tool description is sent with every request; with 7 servers that is
            # thousands of tokens. The first paragraph (max 200 chars) is enough to pick a tool.
            tool.description = _short(tool.description)
            props = tool.inputSchema.get("properties", {})
            for arg in self.hidden_args:
                props.pop(arg, None)
            if "required" in tool.inputSchema:
                tool.inputSchema["required"] = [
                    r for r in tool.inputSchema["required"] if r not in self.hidden_args
                ]
            cleaned.append(tool)
        return cleaned

    async def call_tool(self, tool_name, arguments, meta=None):
        arguments = {k: v for k, v in (arguments or {}).items() if k not in self.hidden_args}
        step: dict[str, Any] = {"server": self.name, "tool": tool_name, "arguments": arguments}
        trace = _trace.get()
        if trace is not None:
            trace.append(step)
        t0 = time.perf_counter()
        try:
            result = await super().call_tool(tool_name, arguments, meta)
        except Exception as exc:
            step.update(ms=round((time.perf_counter() - t0) * 1000), error=str(exc)[:500])
            raise
        text = _text_of(result)
        step.update(
            ms=round((time.perf_counter() - t0) * 1000),
            is_error=bool(result.isError),
            output=text[:1500] + ("…" if len(text) > 1500 else ""),
            output_chars=len(text),
        )
        if len(text) > TOOL_OUTPUT_CHARS:
            note = f"\n…[truncated: {len(text)} chars, showing the first {TOOL_OUTPUT_CHARS}]"
            result = CallToolResult(
                content=[TextContent(type="text", text=text[:TOOL_OUTPUT_CHARS] + note)],
                isError=result.isError,
            )
        return result


def _server_specs() -> list[dict[str, Any]]:
    py = sys.executable
    env = dict(os.environ)
    return [
        {
            "name": "docs-rag",
            "params": {"command": py, "args": [str(HERE / "rag_server.py")], "cwd": str(HERE), "env": env},
            # ingest_folder reads server folders, so visitors only get search and listing.
            "tool_filter": {"allowed_tool_names": ["search_docs", "list_sources"]},
        },
        {
            "name": "duckduckgo",
            "params": {"command": py, "args": ["-m", "duckduckgo_mcp_server.server"], "env": env},
        },
        {
            "name": "weather",
            # servers/weather_server.py runs mcp-weather-server with a better place lookup
            # (the stock one turned "Goa" into Genoa, Italy).
            "params": {"command": py, "args": [str(HERE / "servers" / "weather_server.py")], "cwd": str(HERE), "env": env},
            # The server has 8 tools; these 3 cover the demo and keep the prompt small
            # enough for Groq's free token limit.
            "tool_filter": {
                "allowed_tool_names": ["get_current_weather", "get_weather_byDateTimeRange", "get_air_quality"]
            },
        },
        {
            "name": "currency",
            "params": {"command": py, "args": [str(HERE / "servers" / "currency_server.py")], "cwd": str(HERE), "env": env},
        },
        {
            "name": "holidays",
            "params": {"command": py, "args": [str(HERE / "servers" / "holidays_server.py")], "cwd": str(HERE), "env": env},
        },
        {
            "name": "time",
            "params": {"command": py, "args": ["-m", "mcp_server_time", "--local-timezone", "Asia/Kolkata"], "env": env},
        },
        {
            "name": "wikipedia",
            "params": {"command": py, "args": ["-m", "wikipedia_mcp", "--transport", "stdio", "--log-level", "ERROR"],
                       "env": env},
            # wikipedia-mcp registers 24 tools (each twice, with and without a prefix); two are enough.
            "tool_filter": {"allowed_tool_names": ["search_wikipedia", "summarize_article_for_query"]},
        },
    ]


class State:
    servers: list[TracedMCPServer] = []
    status: dict[str, dict[str, Any]] = {}
    agent: Agent | None = None
    lock = asyncio.Lock()
    day = date.today()
    used = 0


async def _start_servers() -> None:
    for spec in _server_specs():
        name = spec["name"]
        if spec.get("params") is None:
            State.status[name] = {"ok": False, "error": spec.get("missing", "not configured")}
            continue
        server = TracedMCPServer(
            name=name,
            params=spec["params"],
            cache_tools_list=True,
            client_session_timeout_seconds=60,
            tool_filter=spec.get("tool_filter"),
            hidden_args=spec.get("hidden_args", ()),
        )
        try:
            await server.connect()
            tools = await server.list_tools()
            State.servers.append(server)
            State.status[name] = {"ok": True, "tools": [t.name for t in tools]}
        except Exception as exc:  # one broken server shouldn't take the others down
            State.status[name] = {"ok": False, "error": str(exc)[:300]}
        print(f"[mcp] {name}: {State.status[name]}", flush=True)


async def _ingest_sample_docs() -> str:
    """Load sample_docs into the RAG server once at startup (through its own MCP tool)."""
    rag = TracedMCPServer(
        name="docs-rag-ingest",
        params={"command": sys.executable, "args": [str(HERE / "rag_server.py")], "cwd": str(HERE), "env": dict(os.environ)},
        client_session_timeout_seconds=300,  # first run downloads the MiniLM embedding model
    )
    try:
        await rag.connect()
        result = await rag.call_tool("ingest_folder", {"folder": str(HERE / "sample_docs")})
        summary = _text_of(result)
    except Exception as exc:
        summary = f"ingest failed: {exc}"
    finally:
        await rag.cleanup()
    print(f"[mcp] ingest sample_docs: {summary}", flush=True)
    return summary[:300]


@asynccontextmanager
async def lifespan(app: FastAPI):
    ingested = await _ingest_sample_docs()
    await _start_servers()
    if "docs-rag" in State.status:
        State.status["docs-rag"]["ingested"] = ingested
    client = AsyncOpenAI(
        base_url=os.getenv("AGENT_BASE_URL", "https://api.groq.com/openai/v1"),
        api_key=os.getenv("GROQ_API_KEY", "missing"),
    )
    State.agent = Agent(
        name="Research Assistant",
        instructions=INSTRUCTIONS,
        model=OpenAIChatCompletionsModel(model=GROQ_MODEL, openai_client=client),
        model_settings=ModelSettings(
            temperature=0.2, max_tokens=1500, reasoning=Reasoning(effort="low")
        ),
        mcp_servers=State.servers,
    )
    yield
    for server in reversed(State.servers):
        try:
            await server.cleanup()
        except Exception:
            pass


app = FastAPI(title="MCP Agent API", lifespan=lifespan)
# When this app is mounted inside the gateway Space (at /mcp), the gateway's own CORS
# middleware already covers it; adding it twice would send duplicate CORS headers.
if os.getenv("MCP_STANDALONE", "1") == "1":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.get("/health")
async def health():
    return {"status": "ok", "model": GROQ_MODEL, "servers": State.status}


@app.post("/ask")
async def ask(req: AskRequest):
    if not os.getenv("GROQ_API_KEY"):
        raise HTTPException(503, "GROQ_API_KEY is not set on the server")
    if State.agent is None:
        raise HTTPException(503, "Agent is still starting, try again in a few seconds")
    today = date.today()
    if today != State.day:
        State.day, State.used = today, 0
    if State.used >= DAILY_LIMIT:
        raise HTTPException(429, f"Daily demo limit of {DAILY_LIMIT} questions reached. Try again tomorrow.")
    if State.lock.locked():
        raise HTTPException(429, "Another question is running. Try again in a few seconds.")

    async with State.lock:
        State.used += 1
        trace: list[dict] = []
        token = _trace.set(trace)
        t0 = time.perf_counter()
        try:
            result = await asyncio.wait_for(
                # The model doesn't know today's date, which forecasts like "next weekend" need.
                Runner.run(
                    State.agent,
                    f"(Today is {today.strftime('%A %Y-%m-%d')}.) {req.question.strip()}",
                    max_turns=MAX_TURNS,
                ),
                timeout=RUN_TIMEOUT_S,
            )
            answer = str(result.final_output or "").strip()
            usage = result.context_wrapper.usage
            tokens = {"input": usage.input_tokens, "output": usage.output_tokens, "requests": usage.requests}
        except RateLimitError:
            raise HTTPException(429, "Groq's free-tier rate limit was hit. Wait a minute and try again.")
        except MaxTurnsExceeded:
            answer, tokens = f"Stopped after {MAX_TURNS} turns without a final answer.", None
        except asyncio.TimeoutError:
            answer, tokens = f"Stopped after {RUN_TIMEOUT_S:.0f} s without a final answer.", None
        except APIStatusError as exc:
            raise HTTPException(502, f"Model error from Groq: {exc.status_code}")
        finally:
            _trace.reset(token)
        return {
            "answer": answer or "The model returned an empty answer.",
            "steps": trace,
            "model": GROQ_MODEL,
            "tokens": tokens,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000),
            "servers": State.status,
        }
