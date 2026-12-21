"""BladeSky desktop overlay. All UI and approval state lives on the Tk thread."""
import argparse
import json
import queue
import threading

from core import HOME, Changes, Gate, frame, pack, settings, suggest


def check_config():
    try:
        endpoint, model, key = settings(False)
    except Exception:
        print("Configuration invalid: check endpoint and model settings.")
        return 1
    print("Endpoint: configured")
    print("Model: configured")
    print("API key: " + ("configured" if key else "not set (optional)"))
    print("Configuration valid.")
    return 0


def context(root):
    path = HOME / "project.json"
    try:
        saved = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    except (ValueError, OSError):
        return messagebox.showerror("DeepContext", "Cannot read project.json")
    window = tk.Toplevel(root)
    window.title("DeepContext")
    window.transient(root)
    fields = {}
    for name, rows in (("Project", 1), ("Notes", 8), ("Decisions", 5)):
        ttk.Label(window, text=name + (" (one per line)" if name == "Decisions" else "")).pack()
        box = tk.Text(window, width=56, height=rows, wrap="word")
        box.insert("1.0", saved.get(name, ""))
        box.pack()
        fields[name] = box

    def save(copy):
        values = {key: box.get("1.0", "end-1c") for key, box in fields.items()}
        markdown = pack(*values.values())
        try:
            HOME.mkdir(exist_ok=True)
            path.write_text(json.dumps(values), encoding="utf8")
            for filename in ("CONTEXT.md", "AGENTS.md"):
                (HOME / filename).write_text(markdown, encoding="utf8")
            if copy:
                root.clipboard_clear()
                root.clipboard_append(markdown)
            result.config(text=("Copied and saved in " if copy else "Saved in ") + str(HOME))
        except (OSError, tk.TclError):
            result.config(text="Could not finish saving or copying.")

    result = ttk.Label(window)
    result.pack()
    ttk.Button(window, text="Save pack", command=lambda: save(False)).pack(side="left")
    ttk.Button(window, text="Save and copy", command=lambda: save(True)).pack(side="right")
    window.grab_set()


def request(out, cancel, config, task, data, size):
    if cancel.is_set():
        return
    try:
        out.put(suggest(config, task, data, size))
    except HTTPError as exc:
        out.put(("API error %s. Check model, credentials and quota." % exc.code, None))
    except Exception as exc:
        out.put(("Vision request failed (%s)." % type(exc).__name__, None))


class Assistant:
    def __init__(self, root):
        self.root = root
        root.title("BladeSky")
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        panel = ttk.Frame(root, padding=12)
        panel.pack()
        self.status = ttk.Label(panel, font=("Segoe UI", 12, "bold"))
        self.status.pack(anchor="w")
        ttk.Label(panel, text="What are you trying to do?").pack(anchor="w")
        self.task = ttk.Entry(panel, width=50)
        self.task.pack(fill="x")
        controls = ttk.Frame(panel)
        controls.pack(fill="x", pady=6)
        self.fast = tk.BooleanVar()
        self.speed = ttk.Checkbutton(controls, text="Fast model", variable=self.fast)
        self.speed.pack(side="left")
        self.interval = ttk.Entry(controls, width=5)
        self.interval.insert(0, "4")
        self.interval.pack(side="right")
        ttk.Label(controls, text="Seconds  ").pack(side="right")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x")
        self.start_button = ttk.Button(buttons, text="Start sharing", command=self.start)
        self.start_button.pack(side="left")
        ttk.Button(buttons, text="Stop", command=self.stop).pack(side="left")
        self.deep = ttk.Button(buttons, text="DeepContext", command=lambda: context(root))
        self.deep.pack(side="right")
        self.locked = (self.task, self.speed, self.interval, self.start_button, self.deep)
        self.advice = tk.Text(panel, width=46, height=5, wrap="word", state="disabled")
        self.advice.pack(pady=8)
        self.detail = tk.Text(panel, height=6, width=46, wrap="char", state="disabled")
        self.detail.pack()
        self.review = ttk.Button(panel, text="Review action", command=self.show_review)
        self.review.pack(fill="x")
        self.gate = Gate()
        self.timer = self.cancel = None
        self.stop()

    def note(self, text, box=None):
        box = box or self.advice
        box.config(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.config(state="disabled")

    def discard(self):
        self.gate.clear()
        self.review.config(state="disabled", text="Review action", command=self.show_review)
        self.note("" if wininput.api else "Suggestion only", self.detail)

    def stop(self):
        if getattr(self, "row", None):
            self.row.destroy()
            self.row = None
        if self.cancel:
            self.cancel.set()
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = self.cancel = None
        self.discard()
        self.status.config(text="Stopped")
        for widget in self.locked:
            widget.config(state="normal")

    def close(self):
        self.stop()
        self.root.destroy()

    def start(self):
        try:
            self.goal = self.task.get().strip()
            seconds = int(self.interval.get())
            if not self.goal or not 1 <= seconds <= 3600:
                raise ValueError
            self.config = settings(self.fast.get())
        except (ValueError, AttributeError, OSError):
            return messagebox.showerror("Start", "Check task, interval (1–3600 seconds) "
                                        "and endpoint/model settings. See README.")
        host = urlsplit(self.config[0]).netloc
        if not messagebox.askokcancel("Share primary screen?",
                "Send your task and changed screenshots to %s until Stop? "
                "Hide sensitive content first." % host, default="cancel"):
            return
        self.cancel = threading.Event()
        self.changes = Changes()
        self.delay = seconds * 1000
        for widget in self.locked:
            widget.config(state="disabled")
        self.note("")
        self.schedule("Waiting", 350, self.capture)

    def schedule(self, status, delay, callback):
        self.status.config(text=status)
        self.timer = self.root.after(delay, callback)

    def capture(self):
        self.schedule("Capturing", 60, self.sample)

    def sample(self):
        try:
            from PIL import ImageGrab
            image = ImageGrab.grab()
            self.screen = image.size
            x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
            mask = (x-12, y-50, x+self.root.winfo_width()+12, y+self.root.winfo_height()+12)
            data, self.size = frame(image, mask)
        except Exception:
            self.stop()
            self.note("Capture failed. Check Pillow and desktop access.")
            return
        if not self.changes.changed(data):
            self.schedule("Waiting", self.delay, self.capture)
            return
        self.discard()
        self.note("")
        self.schedule("Changed", 100, lambda: self.send(data))

    def send(self, data):
        self.out = queue.Queue()
        threading.Thread(target=request, daemon=True, args=(
            self.out, self.cancel, self.config, self.goal, data, self.size)).start()
        self.schedule("Sending", 100, self.poll)

    def poll(self):
        try:
            advice, action = self.out.get_nowait()
        except queue.Empty:
            self.schedule("Sending", 100, self.poll)
            return
        self.note(advice)
        if self.gate.offer(action, self.size, self.screen):
            self.note(repr(self.gate.action), self.detail)
            if wininput.api:
                self.review.config(state="normal")
        self.schedule("Waiting", self.delay, self.capture)

    def show_review(self):
        ticket = self.gate.ticket
        if not ticket:
            return
        self.root.after_cancel(self.timer)
        self.status.config(text="Paused for approval")
        self.review.config(state="disabled")
        # Separate controls prevent a double-click on Review from approving.
        row = ttk.Frame(self.root)
        row.pack(pady=5)
        self.row = row

        def decide(approved):
            row.destroy()
            self.row = None
            if approved:
                self.gate.approve(ticket, self.countdown)
            else:
                self.discard()
                self.schedule("Waiting", self.delay, self.capture)

        ttk.Button(row, text="Reject", command=lambda: decide(False)).pack(side="left")
        ttk.Button(row, text="Approve once • 3s to focus target",
                   command=lambda: decide(True)).pack(side="right")

    def countdown(self, action):
        self.schedule("Focus target now • Stop cancels", 3000, lambda: self.perform(action))

    def perform(self, action):
        self.discard()
        try:
            wininput.execute(action)
            self.note("Input sent.")
        except Exception:
            self.note("Input blocked or incomplete. Check focus and modifier keys.")
        self.schedule("Waiting", self.delay, self.capture)


def main(argv=None):
    parser = argparse.ArgumentParser(description="BladeSky desktop assistant")
    parser.add_argument("--check-config", action="store_true",
                        help="validate settings without starting the desktop UI")
    args = parser.parse_args(argv)
    if args.check_config:
        return check_config()

    global HTTPError, messagebox, tk, ttk, urlsplit, wininput
    import tkinter as tk
    from tkinter import messagebox, ttk
    from urllib.error import HTTPError
    from urllib.parse import urlsplit
    import wininput

    app = Assistant(tk.Tk())
    app.root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
