# Using Mimo Studio with any AI assistant

Mimo Studio does not need a particular AI. An assistant only writes the script and the scene file. Mimo Studio
then draws, voices and renders the video on your computer, the same way every time. Claude, ChatGPT, Gemini,
Mistral, DeepSeek, Copilot or a local model all get the same guide, generated from the code. A validator catches
their mistakes and explains how to fix them, so the result does not depend on which one you use.

There are three ways to work, from the most automatic to the most universal:

| you use | how | the assistant can see previews |
|---|---|---|
| A coding agent: Claude Code, Codex CLI, Gemini CLI, Cursor, Copilot, Aider ... | open the folder and ask | yes |
| An app that supports MCP: Claude Desktop, Gemini CLI, Cursor, VS Code, LM Studio ... | connect the Mimo MCP server | yes |
| Any chat assistant: ChatGPT, Gemini, Claude, Mistral, DeepSeek ... | `mimo studio` in your browser | you do |

## 1. Coding agents

Open the `mimo-studio` folder in the agent and ask, in any language:

> Make a 35-second Mimo video in Portuguese about why we dream, with lina and max.

The agent reads its instructions from the folder:

| agent | reads |
|---|---|
| Claude Code | [SKILL.md](../SKILL.md) (installed as a skill by `install.py`) and [CLAUDE.md](../CLAUDE.md) |
| Gemini CLI | [GEMINI.md](../GEMINI.md) |
| Codex, Cursor, GitHub Copilot, Jules, Aider, Windsurf, Zed ... | [AGENTS.md](../AGENTS.md) |

Each file leads to the same workflow. The agent runs `mimo guide`, writes the scene file and runs `mimo check`. It
then looks at the contact sheet (`mimo sheet`), fixes what is wrong and renders.

## 2. Apps with MCP

The [Model Context Protocol](https://modelcontextprotocol.io) lets an AI app use tools on your computer. `mimo mcp`
is a Mimo Studio MCP server. It gives the assistant these tools:

- read the guide;
- save, check, preview and render a scene file;
- list, create and preview characters.

The preview pictures go back to the assistant, so it can see its own mistakes.

Print the configuration for your app, with the right paths for your computer:

```bash
mimo mcp --config claude-desktop     # or: claude-code, gemini, codex, cursor, vscode, windsurf, lmstudio
```

| app | where the configuration goes |
|---|---|
| Claude Desktop | Settings > Developer > Edit Config (`claude_desktop_config.json`), then restart the app |
| Claude Code | run the printed `claude mcp add ...` command |
| Gemini CLI | `~/.gemini/settings.json` (merge the `mcpServers` entry) |
| Codex CLI | `~/.codex/config.toml` |
| Cursor | `~/.cursor/mcp.json` |
| VS Code (Copilot agent mode) | `.vscode/mcp.json` in your workspace, or the user `mcp.json` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| LM Studio | Program > Install > Edit `mcp.json` |

Then ask the assistant for a video. The videos are saved in `projects/<name>/`.

ChatGPT (chatgpt.com) can only connect to MCP servers on the internet, not on your computer, so use the browser
studio below with it.

## 3. Any chat assistant, in your browser

The simplest way is the [chat studio](chat-studio.md), where the AI is built in. This section is for assistants that
it cannot reach, such as ChatGPT without an API key.

```bash
mimo studio
```

Open **Expert mode**, or `http://127.0.0.1:8765/advanced`. It runs only on your computer and nothing is sent anywhere
(except the text, to make the voice).

1. **Describe your video**: the topic or your own script, the language, the theme, the length and the characters.
2. **Write the prompt**, copy it, and open ChatGPT, Gemini, Claude or any other assistant. Paste and send.
3. **Paste its whole answer** and click Import. Mimo finds the JSON in the answer. It also repairs comments and
   trailing commas.
4. If something is wrong, Mimo lists the errors. **Copy the fix request**, send it to the assistant, and import its
   new answer under the same project name.
5. Open the project:
   - **Check** makes the voice and places every word;
   - **Preview** shows the contact sheet;
   - **Render** makes the video, which you can watch and download.

You can also edit the scene file in the page.

The same loop in a terminal:

```bash
mimo prompt "why we dream" --language pt --seconds 35 --cast "lina, max" --copy
# paste into the assistant, copy its whole answer, then:
mimo import --clipboard
mimo sheet why-we-dream
mimo render why-we-dream
```

## Tips for good results

- **Any capable model works.** Large models write better scripts. Small local models may need one or two fix
  rounds, but the validator tells them exactly what to change.
- **Review the storyboard** the assistant writes before the JSON. Ask for changes there: it is cheaper than fixing
  the video.
- **Always look at the contact sheet before rendering.** In a chat, you are the one who sees it. Describe what is
  wrong ("the text at 6 s is hidden behind Lina") and import the corrected answer.
- **Structured output.** Tools that accept a JSON Schema can use [scene.schema.json](scene.schema.json). This
  includes the OpenAI and Gemini APIs and editors such as VS Code. To get completion in VS Code, add
  `"$schema": "../../docs/scene.schema.json"` at the top of a `scene.json` in `projects/<name>/`.
- **The vocabulary is always current.** `mimo guide` and `mimo prompt` are built from the code, so new poses,
  objects or characters reach every assistant at once.
