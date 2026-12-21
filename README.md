# BladeSky

A lightweight Tk desktop assistant for Windows 7 SP1 32-bit. Give it a task,
start sharing, and review one suggested step at a time. [MIT licensed](LICENSE).

## Install

Install **Python 3.8.10 Windows x86 (32-bit)** with Tcl/Tk and Add Python to PATH
selected. Use a patched Windows 7 SP1 installation with the Universal C Runtime.
Both Windows 7 and Python 3.8 are end-of-life. Avoid sensitive work on this setup.
From the repository directory in Command Prompt run

```bat
python --version
python -m pip install -r requirements.txt
python bladesky.py
```

Pillow is the only external dependency. The application targets Windows 7 x86.
Native capture and input still need testing on that hardware.

## Connect a vision model

Choose an OpenAI-compatible **Chat Completions** endpoint that accepts base64
JPEG image_url messages. A free vision tier can cost zero within its quota.
No paid account is required by BladeSky. Check provider pricing and limits.
A local vision server also works if your hardware supports it.

Create the folder `%USERPROFILE%\.bladesky` and a UTF-8 `config.json` inside it.
Replace the example endpoint and model IDs with values from your provider.

```json
{
  "endpoint": "https://example.org/v1/chat/completions",
  "model": "your-vision-model",
  "fast_model": "your-smaller-vision-model",
  "api_key": ""
}
```

Supply your own key if required. Environment variables `BLADESKY_ENDPOINT`,
`BLADESKY_MODEL`, `BLADESKY_FAST_MODEL` and `BLADESKY_API_KEY` override the file.
The optional Fast model checkbox selects fast_model. Settings reload at Start.
Use HTTPS, or HTTP on localhost, 127.0.0.1 or [::1]. Redirects are refused.
Keep keys out of source control. The local file is plaintext.

Check the effective endpoint and model settings without opening the desktop UI:

```bat
python -m bladesky --check-config
```

The diagnostic reports whether an API key is set but never displays it. A key
is optional for providers that do not require authentication.

## Screen sharing and control

1. Hide secrets and notifications. Enter a task and an interval (1–3600 seconds).
   Select **Start sharing** and confirm the destination. Keep the always-on-top
   panel visible and move it away from the area you want analyzed.
2. The status shows Capturing, Changed, Sending, Waiting or Stopped. Free vision
   APIs used here don't accept live video. BladeSky masks the panel area,
   downsizes the primary screen to fit 960 × 600, and sends the first JPEG
   and subsequent frames only when their SHA-256 digest changes. A clock,
   animations or moving the panel can trigger requests. Sampling waits for
   the response and then the chosen interval. Restart to retry an unchanged
   failed frame. On free APIs and Windows 7 hardware speed will **not match
   Skydive**. Network, quota and model latency all matter.
3. Treat advice and screen content as untrusted. Check the exact proposed
   operation below the advice. **Review action** pauses capture. Reject it
   or choose **Approve once**. Every single left click (primary-screen pixels),
   type operation (up to 120 printable ASCII characters), or single allowed
   key needs its own approval. No standing permissions or automatic approval.
   Missing Windows input support or malformed responses leave advice only.
4. After approval you have three seconds to focus the intended field for text
   or keys. Clicks go to the displayed absolute position. Keep the layout
   stable and release modifiers. Coordinates can be wrong and focus can change.
   Avoid elevated windows, payments, passwords and irreversible operations.
   Use **Stop** to cancel before dispatch. Stop clears approvals and ends
   sampling. It cannot recall input or an in-flight request. Late replies
   are ignored.

Frames are processed in memory. Only the configured API receives the task and
screenshots. Check its retention policy. Masking is approximate and cannot
protect other windows. Never display secrets while sharing.

## DeepContext

While stopped, open **DeepContext**. Enter one project's name, notes and
decisions (one per line). **Save pack** updates project.json and writes
identical CONTEXT.md and AGENTS.md files inside your local .bladesky folder.
Each save replaces this single project. **Save and copy** also puts the pack
on the clipboard. Fill in the architecture template and review the decision
log before pasting into ChatGPT, Claude, Gemini or Codex. Include permanent
details in Notes since generated files are overwritten. Nothing is uploaded
by DeepContext. Clipboard history or sync may retain copies.

Run the headless tests with `python -m unittest -v`.
