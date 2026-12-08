"""Windows GUI for generating localhost UDP traffic and starting its capture."""
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from queue import Empty, Queue
from tkinter import ttk
import tkinter as tk

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MONITOR_SCRIPT = Path(__file__).with_name("live_monitor.py")
events = Queue()
monitor = None
closing = False
send_buttons = []


def read_monitor(process):
    for line in process.stdout:
        events.put(("log", line.rstrip()))
    events.put(("exit", process.wait()))


def start_capture():
    global monitor
    if monitor is not None:
        return

    try:
        monitor = subprocess.Popen(
            [sys.executable, "-u", str(MONITOR_SCRIPT)],
            cwd=PROJECT_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
    except OSError as error:
        status.set(f"Could not start capture: {error}")
        return

    status.set("Starting capture...")
    start_button.config(state="disabled")
    for button in send_buttons:
        button.config(state="disabled")
    threading.Thread(target=read_monitor, args=(monitor,), daemon=True).start()


def stop_capture():
    if monitor is None:
        return

    stop_button.config(state="disabled")
    status.set("Stopping capture and processing the last batch...")
    try:
        monitor.stdin.write("\n")
        monitor.stdin.flush()
    except (BrokenPipeError, OSError):
        pass


def send_readings(count):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            for number in range(count):
                payload = f"sensor=demo;temperature={21 + number % 3}".encode()
                sender.sendto(payload, ("127.0.0.1", 9999))
        log(f"Sent {count} UDP readings to localhost.")
    except OSError as error:
        log(f"Could not send readings: {error}")


def log(message):
    output.config(state="normal")
    output.insert("end", message + "\n")
    output.see("end")
    output.config(state="disabled")


def poll_monitor():
    global monitor
    try:
        while True:
            kind, value = events.get_nowait()
            if kind == "log":
                log(value)
                if "Capture ON." in value and not closing:
                    status.set("Capture ON")
                    stop_button.config(state="normal")
                    for button in send_buttons:
                        button.config(state="normal")
            else:
                monitor = None
                start_button.config(state="normal")
                stop_button.config(state="disabled")
                for button in send_buttons:
                    button.config(state="disabled")
                status.set("Capture OFF" if value == 0 else "Capture stopped. Check the log.")
                if closing:
                    window.destroy()
                    return
    except Empty:
        pass
    window.after(150, poll_monitor)


def close_window():
    global closing
    closing = True
    if monitor is None:
        window.destroy()
    else:
        stop_capture()


window = tk.Tk()
window.title("NIDS Live Demo")
window.geometry("700x380")
panel = ttk.Frame(window, padding=14)
panel.pack(fill="both", expand=True)

status = tk.StringVar(value="Capture OFF")
ttk.Label(panel, textvariable=status, font=("Segoe UI", 15, "bold")).pack(anchor="w")

buttons = ttk.Frame(panel)
buttons.pack(anchor="w", pady=12)

start_button = ttk.Button(buttons, text="Start capture", command=start_capture)
start_button.pack(side="left", padx=3)
stop_button = ttk.Button(buttons, text="Stop capture", command=stop_capture, state="disabled")
stop_button.pack(side="left", padx=3)
for count in (3, 24):
    button = ttk.Button(
        buttons,
        text=f"Send {count} readings",
        command=lambda n=count: send_readings(n),
        state="disabled",
    )
    button.pack(side="left", padx=3)
    send_buttons.append(button)
ttk.Button(
    buttons,
    text="Open dashboard",
    command=lambda: webbrowser.open("http://localhost:3000"),
).pack(side="left", padx=3)

output = tk.Text(panel, height=13, wrap="word", state="disabled")
output.pack(fill="both", expand=True)
window.protocol("WM_DELETE_WINDOW", close_window)
window.after(150, poll_monitor)
window.mainloop()
