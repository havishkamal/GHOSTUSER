# GhostUser

Give it a website URL and a task. A Gemini-driven agent uses the site in a real
Chromium browser and reports where it got stuck.

## Start here (Windows, no coding needed)

1. Install **Python 3.13** from https://www.python.org/downloads/ and tick
   **Add python.exe to PATH** in the installer.
2. Unzip the project and double-click **`setup.bat`**. Paste your Gemini key
   (from https://aistudio.google.com/apikey) into the Notepad window, save, close.
3. Double-click **`check_key.bat`**. It should say `WORKING`.
4. Double-click **`start.bat`**, then press **Run GhostUser** in your browser.

If Windows shows "Windows protected your PC", that is its standard warning for
downloaded scripts. You can open any `.bat` file in Notepad to see what it does.

**Never upload the file named `.env`: it contains your key.**

## Manual setup (PowerShell)

Needs Python 3.10 or newer (tested on 3.13, Linux).

```powershell
cd ghostuser
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env
notepad .env        # paste your key after GEMINI_API_KEY=
```

If activation is blocked, run this once in the same window, then activate again:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`

Get a key at https://aistudio.google.com/apikey.

## Try it on the demo shop

Window 1:

```powershell
.\.venv\Scripts\Activate.ps1
python -m demo_site.server --port 8000
```

Window 2:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

The defaults are already filled in (task "Order the Blue Mug", expected text
"Order confirmed"). Press **Run GhostUser**.

The demo's deliberately confusing step is the Review page: the big green
**Continue** button abandons the order, and the small grey **Proceed without
changes** places it. A real model may or may not fall for it; results vary from
run to run.

## Command line

```powershell
python -m ghostuser.cli --url http://127.0.0.1:8000/ --task "Order the Blue Mug" `
  --persona in_a_hurry --expect-text "Order confirmed" --expect-url /order/complete
```

A site that is not on localhost must be confirmed with `--confirm-url`
(repeatable), and only if you own it or have permission to test it:

```powershell
python -m ghostuser.cli --url https://staging.yoursite.example/ --confirm-url https://staging.yoursite.example/ `
  --task "Sign up for the newsletter" --expect-text "Check your inbox"
```

Exit code: `0` success, `1` the run finished without success, `2` it could not start.
Add `--headed` to watch the browser. Each run is saved in `runs\` with
`report.json`, one screenshot per step and a final screenshot.

## Tests

```powershell
python -m pytest
```

No API key or internet is needed. The tests use real Chromium, the demo shop, a
scripted fake model, and a local stub that imitates the Gemini REST API.
**They do not prove anything about how real Gemini behaves.**

## How it decides things

- **One action per step.** Gemini gets the task, its history, the page text and
  only the elements a user can currently see and reach, and returns one action.
- **Success is checked by code** after every step, from your expected text and/or
  URL. If both are given, both must match. Saying "done" does not count. A check
  that is already true on the first page is rejected.
- **Text** matching ignores case and extra spaces. A **URL path** must match
  exactly (a trailing slash is ignored; query and `#fragment` only if you give them).
- **At most 15 steps.** The same action on the same page state for the 3rd time
  is a loop.
- **User types:**

  | | First-time visitor | Someone in a hurry |
  |---|---|---|
  | Behaviour (prompt) | reads carefully | skims, clicks the obvious |
  | Page text it sees | 4000 characters | 800 characters |
  | Gives up after | 4 failed or ineffective actions in a row | 2 |

- **Report:** items marked *measured* were observed by code. Items marked
  *agent's opinion* are the model's own remarks about confusion.

## Safety and privacy

- Only `localhost`, `127.0.0.1`, `::1` and origins you confirm can be **opened as
  pages**, including through redirects, scripts and new tabs.
- This fence covers page navigations only. An allowed page can still load images
  and scripts, or send background requests, to other hosts, as in any browser.
- The agent really clicks and submits, and accepts pop-up dialogs, including
  "are you sure?". Use a test environment and throwaway accounts.
- Page text and element labels are **sent to Google**. Check Google's data terms
  for your plan, and do not use real personal data. Screenshots stay on your computer.
- Whatever you put in the task box is sent to Google and saved in `report.json`.
- Website text could try to instruct the model. The model can only choose from a
  fixed set of actions, but do not point it at sites you do not trust.
- The API key is read from the environment or `.env`. `.env` is git-ignored.

## Limitations

- Content inside iframes and shadow DOM is not seen. At most 60 elements per screen.
- No file upload, hover menus, drag and drop or CAPTCHAs.
- Success text shown only in a pop-up dialog is not detected.
- Pages whose text changes constantly (clocks, tickers) can hide loops; the
  15-step limit still applies.
- Redirects are replayed as fresh page loads so each hop can be checked. A form
  submission answered with a 307/308 redirect is not supported.
- A model is not a human. Treat findings as leads to check with real users.

## Troubleshooting

| Message | Fix |
|---|---|
| `GEMINI_API_KEY is not set` | Add the key to `.env` and run from the project folder. |
| `Executable doesn't exist` | `python -m playwright install chromium` |
| Model not found | Set `GEMINI_MODEL` in `.env` to a model your key can use. |
| Could not open `http://127.0.0.1:8000/` | Start the demo site (window 1). |

## Layout

```
app.py              Streamlit report
ghostuser/          agent, browser, Gemini client, safety, success check, CLI
demo_site/          local shop with the confusing step
tests/              unit, browser, app and end-to-end tests
```
