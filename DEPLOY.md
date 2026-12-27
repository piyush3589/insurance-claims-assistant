# Deploy the web app (free)

The app is one Streamlit page (`app.py`) that runs the agent and the mock API in the same process.
The Gemini key lives on the server only. Never put it in the code, in GitHub, or in the browser.

## Option 1: Streamlit Community Cloud (simplest)

1. The repo must be on GitHub (public) with `app.py` and `requirements.txt` at the top level.
2. Go to share.streamlit.io, sign in with GitHub, click **Create app**.
3. Pick the repo, branch `main`, main file `app.py`.
4. Open **Advanced settings** and paste into **Secrets** (TOML format):
   ```
   GEMINI_API_KEY = "your-key"
   DAILY_LIMIT = "300"
   SESSION_LIMIT = "20"
   ```
5. Deploy. The first build takes a few minutes. You get a `*.streamlit.app` link.
6. Test it yourself: vehicle lookup, a quote, an issue (Confirm and Cancel), and one injection message.

Free apps go to sleep after a few days without visitors. A visitor wakes them with one click.

## Option 2: Hugging Face Spaces

1. Create a Space, SDK **Streamlit**, public.
2. Push this repo to the Space. The Space's `README.md` must start with:
   ```
   ---
   title: Motor Insurance Assistant
   sdk: streamlit
   app_file: app.py
   ---
   ```
3. Space **Settings > Variables and secrets**: add `GEMINI_API_KEY` as a *secret*.

## Before you share the link

- Never enable billing on the Google project that owns the key. Then the worst case is a used-up free quota, not a bill.
- `DAILY_LIMIT` caps messages per day on your key, `SESSION_LIMIT` caps one browser session. Visitors can also paste their own key.
- Free-tier prompts may be used by Google to improve its products. The page warns visitors not to type personal details,
  and blocks messages that contain Aadhaar, PAN, GSTIN, phone, email or IFSC (lowercase PAN, names and addresses are not detected).
- Each browser session gets its own empty in-memory database. A restart or sleep wipes it.
- If the key ever appears in a commit, revoke it in Google AI Studio and make a new one. Deleting the repo is not enough.
