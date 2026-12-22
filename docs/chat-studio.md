# The chat studio

```bash
mimo studio
```

This opens `http://127.0.0.1:8765`: a chat that makes videos. Pick one or several characters, tell your idea, and the
video arrives in the conversation. If the idea is not clear, it asks one question. Then ask for changes in the same
chat ("shorter", "replace Max with Clara", "a sadder ending"): every version is kept.

Under the message box you add pictures and choose the characters (up to 4), the style, the length and the voices. The buttons remember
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

## Voices

By default every character speaks with a voice of its own, chosen from its gender and age: Nana sounds like an old
woman, Noa like a child, and the narrator tells the rest. Microsoft's free voices have
children and adults only, so old age is acted: slower, lower, with a slight tremble. You can also choose one narrator,
a man or a woman, who reads everything.

## Your own pictures

- **+ Pictures** (or drop them on the page): up to 8 photos or drawings become the sets of the video. Choose *No
  character* for a video made of pictures only, with camera moves.
- **Add mine**, at the end of the cast: a picture on a plain background becomes a character. Its background is
  removed; give it a name, a gender and an age, and it gets a voice to match. A full picture moves like a paper puppet;
  a head is placed on a drawn body with moving arms and legs. Right-click it to remove it. Only use pictures you have
  the right to use.

## CapCut

**Edit in CapCut**, on a Mac with CapCut installed, prepares the layers of a video (picture without captions, voice,
music, sound effects, subtitles), shows their folder and opens CapCut: drag the files into a project. CapCut has no
official way for another program to do that last step.

## The Cinema style

`cinema` puts the characters in painted sets with light, fog, dust and film grain, and slow music made by Mimo.

- The sets are painted for free, without an account, by Pollinations: one picture every 45 seconds, with a small
  "pollinations.ai" mark in the corner. A video uses at most three places, painted while the voice is recorded.
- With a free [Cloudflare](https://developers.cloudflare.com/workers-ai/) account, FLUX.2 paints them instead: no
  logo, no queue, about 60 pictures a day. Paste your account ID and a Workers AI token in the AI window.
- With a Gemini key, you can turn on Nano Banana. **Google bills each picture**, so it is off by default.
- If a painter fails, the free one takes over.
- If you have a [Higgsfield](https://higgsfield.ai) account, you can turn on its painter in the same window. **It spends
  your credits**, so it is off by default, and the price is shown before you turn it on.
- Without internet, a drawn set replaces the painting.

## The Stroll style

![The five places of the Stroll style](images/stroll.jpg)

`stroll` is for everyday stories: the characters walk and a street, a station, a forest, the seaside or a hall scrolls
past them. The light turns warm or dark on a word of the story, and a close shot can show a face. Everything is drawn on
your computer, without internet except for the voice.

The other styles (`pop`, `chalk`, `ink`, `cave`) need no picture either and are ready sooner than Cinema.

## From your phone or another computer

`mimo studio --online` prints a long access code. Then a tunnel, for example
[Cloudflare's](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/)
`cloudflared tunnel --url http://127.0.0.1:8765`, gives an address that asks for this code. The videos are still made
by your computer, which must stay on. From outside, the keys, the sign-ins and the paid painters are out of reach.
Keep the code to yourself: whoever has it uses your studio and your AIs.

## Privacy

- The page only answers to your own computer, unless you start it with `--online`. Conversations stay in `projects/.chats/`, videos in `projects/`.
- Mimo never sees a password or an e-mail address: you sign in on the provider's own page, in its own program.
- API keys are stored in `~/.config/mimo-studio/settings.json`, readable by you only, never in the project folder.
- What you write goes to the AI you chose; the narration goes to Microsoft Edge's voice service; the descriptions of
  the sets go to the painter. Your pictures go to the AI you chose if it can see (Gemini, local AI, other service). With the local AI and a style other than Cinema, only the narration leaves the computer.

The former page, to work with ChatGPT or any other chat by copy and paste and to edit scene files, is under **Expert
mode** (`/advanced`): see [ai-assistants.md](ai-assistants.md).
