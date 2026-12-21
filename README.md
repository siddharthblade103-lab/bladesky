# BladeSky

BladeSky is a small, human-approved desktop screen assistant for Windows 7 SP1
32-bit and Python 3.8 32-bit. It uses only Python's standard library. The
assistant captures the desktop, sends the task and screenshot to an
OpenAI-compatible chat/vision API using your own API key, then asks you before
each individual proposed action. It never executes a model plan automatically.

## Requirements

- Windows 7 SP1, 32-bit, with the KB2533623 update and current system root
  certificates. Python 3.8 requires this update on Windows 7.
- Python 3.8 32-bit, installed with Tcl/Tk. The `py` launcher is optional but
  used by the included Python run script.
- An API key and a chat/vision model that accepts OpenAI-compatible
  `/chat/completions` requests with PNG data URLs.
- Network access and a Windows configuration that can negotiate the API
  provider's TLS requirements. Windows 7 is end-of-life; some current API
  providers may require TLS or certificates this OS cannot supply.

BladeSky has no pip dependencies. It cannot provide screen capture or input
control on non-Windows systems; the GUI can still be imported/run there for
development, but those operations report that Windows is required.

## Install and run on Windows 7 32-bit

1. Install all Windows 7 updates, including SP1 and KB2533623, and ensure the
   system has current trusted root certificates.
2. Install the 32-bit Python 3.8 release with Tcl/Tk. Python 3.8.10 was the last
   3.8 release with prebuilt Windows installers. In the installer, enable the
   Python launcher if you want to use the launcher command below.
3. Download/extract this repository, then open Command Prompt in its folder.
4. Start the GUI with either:

   ```bat
   py -3.8-32 run_bladesky.py
   ```

   or:

   ```bat
   py -3.8-32 -m bladesky
   ```

   If the launcher is unavailable, use the full path to the 32-bit interpreter:

   ```bat
   C:\Python38-32\python.exe run_bladesky.py
   ```

5. Enter the API base URL, vision model name, and API key; click **Save
   settings**. The key is stored in the current user's local configuration
   directory, not in this project:

   `%APPDATA%\BladeSky\config.json`

   `config.example.json` is a template only; copy values into the app rather
   than placing a real key in the repository. The settings file contains the
   key in plaintext, so protect your Windows account and do not share that file.
6. Describe a task and click **Capture screen and generate plan**. The entire
   desktop screenshot and task are sent to the configured provider. Review each
   proposed action and choose **Approve this action** or **Reject and stop
   plan**. Rejection stops the remainder of the plan.

The base URL may be the provider root or the `/v1` endpoint; BladeSky appends
`/chat/completions`. The selected model must accept image input. HTTP URLs are
allowed for local development but trigger an explicit warning because the API
key and screenshot are not encrypted in transit.

## Safety and privacy

- No model-proposed action is executed without an individual approval.
- **Emergency stop** prevents pending/future actions; it also stops text entry
  between characters. A network request already in progress may take until its
  timeout to return, but its result will not be executed after a stop.
- **Dry run** still requests a screenshot-based plan and requires per-action
  approval, but never sends mouse or keyboard input.
- The model can be wrong. Inspect the target and proposed action before
  approval. Avoid using the assistant for passwords, payments, security
  settings, destructive operations, or other sensitive tasks.
- Screenshots include everything visible on the desktop and are sent to the
  configured API. Use a provider and endpoint you trust.
- BladeSky does not log the API key. The local settings file stores it as
  plaintext; the OS user profile is the only protection provided by default.
- Windows may block synthetic input across privilege boundaries or on secure
  desktops. BladeSky reports errors rather than retrying or bypassing them.

## Development and tests

From the repository root, run:

```sh
python -m unittest discover -v
python -m bladesky
```

Tests use only the standard library and do not require Windows, a network
connection, or an API key. `config.example.json` contains no credential and
should never be populated with a real one in a commit.
Open-source lightweight Windows 7 32-bit desktop AI screen assistant (Python 3.8, BYOK, approval before every action)
