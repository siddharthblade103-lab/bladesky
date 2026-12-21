import threading
import tkinter as tk
import ctypes
from tkinter import messagebox, ttk

from .actions import ActionPlanError, execute_if_approved, parse_action_plan
from .api import APIError, request_plan
from .capture import ScreenCaptureError, capture_screenshot
from .config import Config, load_config, save_config
from .input_win32 import InputExecutionError, Win32InputExecutor


class BladeSkyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BladeSky")
        self.root.geometry("760x720")
        self.root.minsize(620, 560)
        self.stop_event = threading.Event()
        self.plan = []
        self.plan_index = 0
        self.executor = None
        self.approval_window = None
        self.busy = False
        self.worker_active = False
        self.closing = False

        try:
            config = load_config()
        except ValueError as error:
            config = Config()
            messagebox.showerror("Settings error", str(error), parent=root)
        self.base_url_var = tk.StringVar(value=config.base_url)
        self.model_var = tk.StringVar(value=config.model)
        self.api_key_var = tk.StringVar(value=config.api_key)
        self.dry_run_var = tk.BooleanVar(value=False)
        self._build_ui()
        self._log("Ready. Screenshots are sent to the configured API only after you click Generate plan.")
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(4, weight=1)
        frame.rowconfigure(7, weight=1)

        ttk.Label(frame, text="API base URL").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.base_url_var).grid(
            row=0, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=3
        )
        ttk.Label(frame, text="Model").grid(row=1, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.model_var).grid(
            row=1, column=1, sticky="ew", padx=(8, 8), pady=3
        )
        ttk.Label(frame, text="API key").grid(row=2, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.api_key_var, show="*").grid(
            row=2, column=1, sticky="ew", padx=(8, 8), pady=3
        )
        ttk.Button(frame, text="Save settings", command=self._save_settings).grid(
            row=2, column=2, sticky="ew", pady=3
        )

        ttk.Label(frame, text="What should BladeSky do?").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(8, 2)
        )
        self.task_text = tk.Text(frame, height=4, wrap="word")
        self.task_text.grid(row=4, column=0, columnspan=3, sticky="nsew")
        controls = ttk.Frame(frame)
        controls.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
        self.generate_button = ttk.Button(
            controls, text="Capture screen and generate plan", command=self._start
        )
        self.generate_button.pack(side="left")
        ttk.Checkbutton(
            controls, text="Dry run (never send input)", variable=self.dry_run_var
        ).pack(side="left", padx=12)
        self.stop_button = ttk.Button(
            controls, text="Emergency stop", command=self._stop_plan
        )
        self.stop_button.pack(side="right")

        ttk.Label(frame, text="Proposed actions").grid(
            row=6, column=0, columnspan=3, sticky="w"
        )
        self.plan_list = tk.Listbox(frame, height=7, activestyle="none")
        self.plan_list.grid(row=7, column=0, columnspan=3, sticky="nsew", pady=(2, 8))
        ttk.Label(frame, text="Action log").grid(
            row=8, column=0, columnspan=3, sticky="w"
        )
        self.log_text = tk.Text(frame, height=8, wrap="word", state="disabled")
        self.log_text.grid(row=9, column=0, columnspan=3, sticky="nsew", pady=(2, 0))
        frame.rowconfigure(9, weight=1)

    def _log(self, message):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message.rstrip() + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _schedule(self, callback, *args):
        if self.closing:
            return
        try:
            self.root.after(0, callback, *args)
        except tk.TclError:
            if not self.closing:
                raise

    def _save_settings(self, show_message=True):
        config = Config(
            base_url=self.base_url_var.get(),
            model=self.model_var.get(),
            api_key=self.api_key_var.get(),
        )
        try:
            path = save_config(config)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not save settings", str(error), parent=self.root)
            return None
        if show_message:
            self._log("Settings saved locally to {}.".format(path))
            messagebox.showinfo(
                "Settings saved",
                "Settings (including the API key) are stored locally at:\n{}".format(
                    path
                ),
                parent=self.root,
            )
        return config

    def _start(self):
        if self.busy:
            return
        task = self.task_text.get("1.0", "end").strip()
        if not task:
            messagebox.showerror(
                "Task required", "Describe the task before generating a plan.", parent=self.root
            )
            return
        config = self._save_settings(show_message=False)
        if config is None:
            return
        if config.base_url.strip().lower().startswith("http://"):
            if not messagebox.askyesno(
                "Unencrypted API connection",
                "This API URL uses HTTP. Your API key and screenshot will not be "
                "encrypted in transit. Continue?",
                parent=self.root,
            ):
                return
        self.stop_event.clear()
        self.busy = True
        self.worker_active = False
        self.plan = []
        self.generate_button.configure(state="disabled")
        self.plan_list.delete(0, "end")
        self._log("Capturing the screen and requesting a plan...")
        threading.Thread(
            target=self._generate_worker,
            args=(config, task),
            daemon=True,
        ).start()

    def _generate_worker(self, config, task):
        try:
            image, width, height = capture_screenshot()
            if self.stop_event.is_set():
                self._schedule(self._generation_cancelled)
                return
            response = request_plan(config, task, image, width, height)
            plan = parse_action_plan(response, width, height)
            if self.stop_event.is_set():
                self._schedule(self._generation_cancelled)
                return
            self._schedule(self._plan_ready, plan, width, height)
        except (
            ScreenCaptureError,
            APIError,
            ActionPlanError,
            OSError,
            ValueError,
            UnicodeError,
            ctypes.ArgumentError,
        ) as error:
            self._schedule(self._generation_failed, str(error))

    def _generation_failed(self, message):
        if self.stop_event.is_set():
            self._generation_cancelled()
            return
        self.busy = False
        self.generate_button.configure(state="normal")
        self._log("Plan failed: " + message)
        messagebox.showerror("Could not generate plan", message, parent=self.root)

    def _generation_cancelled(self):
        self.busy = False
        self.generate_button.configure(state="normal")
        self._log("Stopped before any action was run.")

    def _plan_ready(self, plan, width, height):
        if self.stop_event.is_set():
            self._generation_cancelled()
            return
        self.plan = plan
        self.plan_index = 0
        self.executor = None
        self.plan_width = width
        self.plan_height = height
        for index, action in enumerate(plan, 1):
            self.plan_list.insert("end", "{}. {}".format(index, self._describe(action)))
        self._log(
            "Received {} proposed action(s). Each requires separate approval."
            .format(len(plan))
        )
        self._present_next_action()

    def _describe(self, action):
        kind = action["action"]
        if kind in ("click", "double_click"):
            return "{} at ({}, {})".format(kind.replace("_", " "), action["x"], action["y"])
        if kind == "type_text":
            return "type text: {!r}".format(action["text"])
        if kind == "key_press":
            return "press key: {}".format(action["key"])
        if kind == "hotkey":
            return "hotkey: {}".format(" + ".join(action["keys"]))
        if kind == "scroll":
            return "scroll {} at ({}, {})".format(
                action["amount"], action["x"], action["y"]
            )
        if kind == "wait":
            return "wait {} seconds".format(action["seconds"])
        return "done: {}".format(action["message"])

    def _present_next_action(self):
        if self.stop_event.is_set():
            self._finish_plan("Emergency stop active; no further actions will run.")
            return
        if self.plan_index >= len(self.plan):
            self._finish_plan("Plan complete.")
            return
        index = self.plan_index
        action = self.plan[index]
        window = tk.Toplevel(self.root)
        self.approval_window = window
        window.title("Approve action {}/{}".format(index + 1, len(self.plan)))
        window.transient(self.root)
        window.resizable(False, False)
        body = ttk.Frame(window, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="Review this proposed action. Nothing runs unless you approve it.",
            wraplength=440,
        ).pack(anchor="w", pady=(0, 12))
        ttk.Label(
            body,
            text="Proposed action:",
        ).pack(anchor="w")
        details = ttk.Frame(body)
        details.pack(fill="both", expand=True, pady=(4, 0))
        description = tk.Text(details, height=8, width=56, wrap="word")
        scrollbar = ttk.Scrollbar(details, command=description.yview)
        description.configure(yscrollcommand=scrollbar.set)
        description.insert("1.0", self._describe(action))
        description.configure(state="disabled")
        description.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        if self.dry_run_var.get():
            ttk.Label(body, text="Dry run is on: approval will log, not send input.").pack(
                anchor="w", pady=(10, 0)
            )
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(
            buttons,
            text="Approve this action",
            command=lambda: self._approve_current(window),
        ).pack(side="left")
        ttk.Button(
            buttons,
            text="Reject and stop plan",
            command=lambda: self._reject_current(window),
        ).pack(side="right")
        window.protocol("WM_DELETE_WINDOW", lambda: self._reject_current(window))
        window.update_idletasks()
        window.geometry(
            "+{}+{}".format(
                self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 80
            )
        )

    def _approve_current(self, window):
        if window is not self.approval_window or self.stop_event.is_set():
            return
        window.destroy()
        self.approval_window = None
        action = self.plan[self.plan_index]
        description = self._describe(action)
        if action["action"] == "done":
            self._log("Approved completion: " + action["message"])
            self.plan_index += 1
            self._present_next_action()
            return
        if self.dry_run_var.get():
            self._log("Dry run: approved but did not execute: " + description)
            self.plan_index += 1
            self.root.after(0, self._present_next_action)
            return
        if self.executor is None:
            try:
                self.executor = Win32InputExecutor(
                    self.plan_width, self.plan_height
                )
            except InputExecutionError as error:
                self._finish_plan(str(error))
                messagebox.showerror("Input unavailable", str(error), parent=self.root)
                return
        self._log("Approved: " + description)
        self.worker_active = True
        threading.Thread(
            target=self._execute_worker,
            args=(action,),
            daemon=True,
        ).start()

    def _execute_worker(self, action):
        try:
            executed = execute_if_approved(
                action, True, self.executor.execute, self.stop_event
            )
            self._schedule(self._action_finished, action, executed, None)
        except InputExecutionError as error:
            self._schedule(self._action_finished, action, False, str(error))
        except (OSError, ValueError, ctypes.ArgumentError) as error:
            self._schedule(self._action_finished, action, False, str(error))

    def _action_finished(self, action, executed, error):
        self.worker_active = False
        if error:
            self._log("Stopped: " + error)
            self._finish_plan("Plan stopped after an input error.")
            if not self.stop_event.is_set():
                messagebox.showerror("Action could not run", error, parent=self.root)
            return
        if executed:
            self._log("Executed: " + self._describe(action))
        elif self.stop_event.is_set():
            self._log("Emergency stop prevented the approved action.")
            self._finish_plan("Emergency stop active; no further actions will run.")
            return
        self.plan_index += 1
        self.root.after(0, self._present_next_action)

    def _reject_current(self, window):
        if window is not self.approval_window:
            return
        window.destroy()
        self.approval_window = None
        self.stop_event.set()
        self._finish_plan("Action rejected; the rest of the plan was discarded.")

    def _stop_plan(self):
        self.stop_event.set()
        if self.approval_window is not None:
            self.approval_window.destroy()
            self.approval_window = None
        if self.busy:
            self._log("Emergency stop requested.")
        if self.busy and self.plan and not self.worker_active:
            self._finish_plan("Emergency stop active; no further actions will run.")
        elif self.busy:
            self._log("Waiting for the current request to return; it will not execute.")
        else:
            self._log("Emergency stop is set.")

    def _finish_plan(self, message):
        self.busy = False
        self.generate_button.configure(state="normal")
        self._log(message)

    def _close(self):
        self.closing = True
        self.stop_event.set()
        if self.approval_window is not None:
            self.approval_window.destroy()
        self.root.destroy()


def main():
    root = tk.Tk()
    BladeSkyApp(root)
    root.mainloop()
