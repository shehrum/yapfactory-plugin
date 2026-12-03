# Yap Factory plugin

Hire UGC creators and run campaigns on [Yap Factory](https://yapfactory.com) from Claude, Codex and ChatGPT.

The plugin adds the Yap Factory MCP server (`https://yapfactory.com/mcp`) and three skills: running a UGC campaign, scheduling posts to your own TikTok and Instagram, and (for creators) finding work. You sign in to Yap Factory the first time. No tool moves money: starting a deal and approving a draft happen on yapfactory.com.

## Claude Code

```
/plugin marketplace add shehrum/yapfactory-plugin
/plugin install yapfactory@yapfactory
```

Then run `/mcp`, pick yapfactory and sign in.

## Codex

```
codex plugin marketplace add shehrum/yapfactory-plugin
codex plugin add yapfactory@yapfactory
```

## Without the plugin

Add the server on its own: `https://yapfactory.com/mcp`. Steps for claude.ai, ChatGPT, Cursor and VS Code are in the [docs](https://yapfactory.com/developers/mcp).

## Cline and other MCP clients

Add `https://yapfactory.com/mcp` as a Streamable HTTP server and sign in when asked. [`llms-install.md`](llms-install.md) has the exact config, including an API-key variant for headless agents.

## Vercel AI SDK

Building your own agent? `npm install @yapfactory/ai-sdk ai` gives `generateText` and `streamText` every Yap Factory operation as a tool. Source in [`ai-sdk/`](ai-sdk), docs at [yapfactory.com/developers/ai-sdk](https://yapfactory.com/developers/ai-sdk).

## Python, LangChain and CrewAI

`pip install yapfactory` (extras: `yapfactory[langchain]`, `yapfactory[crewai]`). Source in [`python/`](python), docs at [yapfactory.com/developers/python](https://yapfactory.com/developers/python).

## What's here

- `.claude-plugin/marketplace.json`: the marketplace, for Claude.
- `.agents/plugins/marketplace.json`: the marketplace, for Codex.
- `plugins/yapfactory/`: the plugin. `.claude-plugin/plugin.json` and `.mcp.json` for Claude; `.codex-plugin/plugin.json` and `mcp.json` for Codex and ChatGPT; `skills/` for both.
- `ai-sdk/`: the `@yapfactory/ai-sdk` npm package for the Vercel AI SDK.
- `python/`: the `yapfactory` Python package, with LangChain and CrewAI tools.

Docs: https://yapfactory.com/developers · Support: support@yapfactory.com · Licence: MIT
