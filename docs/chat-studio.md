# The chat studio

```bash
mimo studio
```

This opens `http://127.0.0.1:8765`: a chat that makes videos. Pick one or several characters, tell your idea, and the
video arrives in the conversation. If the idea is not clear, it asks one question. Then ask for changes in the same
chat ("shorter", "replace the cat with a robot", "a sadder ending"): every version is kept.

Under the message box you choose the characters (up to 4), the style, the length and the voice. The buttons remember
your last choice.

## Which AI writes the videos

Click the AI's name at the top right. Everybody uses their own account, or none.

| AI | what you need | good to know |
|---|---|---|
| **Claude** | your own Claude plan | The studio runs the official, unmodified Claude Code program. The first time, *Connect* opens Anthropic's own sign-in page. |
| **Gemini** | a free key from [Google AI Studio](https://aistudio.google.com/apikey) | Free within Google's limits. |
| **Local AI** | [Ollama](https://ollama.com/download), then one click | Free, private and offline. Downloads 7 GB once; 16 GB of memory advised. One to three minutes per answer. |
| **Free online AI** | nothing | [Pollinations](https://pollinations.ai). One answer every 45 seconds, and sometimes out of order. |
| **Another service** | a key and a model name | Anything compatible with the OpenAI API. |

The best one that is ready is used unless you choose. Small AIs make small mistakes (a word that is not spoken, a
misspelled pose): Mimo mends them by itself (`mimo/repair.py`).

## The Cinema style

`cinema` puts the characters in painted sets with light, fog, dust and film grain, and slow music made by Mimo.

- The sets are painted for free, without an account, by Pollinations: one picture every 45 seconds, with a small
  "pollinations.ai" mark in the corner. A video uses at most three places, painted while the voice is recorded.
- If you have a [Higgsfield](https://higgsfield.ai) account, you can turn on its painter in the same window. **It spends
  your credits**, so it is off by default, and the price is shown before you turn it on.
- Without internet, a drawn set replaces the painting.

The other styles (`pop`, `chalk`, `ink`, `cave`) need no picture and are ready sooner.

## Privacy

- The page only answers to your own computer. Conversations stay in `projects/.chats/`, videos in `projects/`.
- Mimo never sees a password or an e-mail address: you sign in on the provider's own page, in its own program.
- API keys are stored in `~/.config/mimo-studio/settings.json`, readable by you only, never in the project folder.
- What you write goes to the AI you chose; the narration goes to Microsoft Edge's voice service; the descriptions of
  the sets go to the painter. With the local AI and a style other than Cinema, only the narration leaves the computer.

The former page, to work with ChatGPT or any other chat by copy and paste and to edit scene files, is under **Expert
mode** (`/advanced`): see [ai-assistants.md](ai-assistants.md).
