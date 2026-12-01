"""
Know Your Alfaisal - player program with a GUI (SE239 course project, topic 2.6)
================================================================================
Join the quiz with a name, answer questions with the A-D buttons, and watch
the live scoreboard. Works with server.py.

Run:
    python client_gui.py

What the buttons send:
    Connect        -> LOGIN <name>
    Start quiz     -> START
    A / B / C / D  -> ANSWER <letter>
    Refresh        -> SCORES
    Disconnect     -> QUIT

Two threads, the pattern from the lectures:
    GUI thread       window, buttons, SENDS lines, and decides what each line means
    receiver thread  blocks on readline() and puts each raw line in a queue
    poll_events() empties the queue every 100 ms. Only the GUI thread touches widgets.

Team:
  Joud Alahmadi  (202502513) - Client Lead, Messages & Data Lead
  Tala Alhussain (202503421) - Server Lead, Testing & Demo Lead
"""
import datetime
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

POLL_MS = 100
LETTERS = ("A", "B", "C", "D")
NORMAL_BG = "#F3F4F6"
CHOSEN_BG = "#DBE7F7"
RIGHT_BG = "#C8E6C9"
WRONG_BG = "#FFCDD2"


class QuizClientApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.sock: socket.socket | None = None
        self.events: queue.Queue = queue.Queue()
        self.name = ""
        self.logged_in = False
        self.question_open = False
        self.my_answer = None
        self.deadline = 0.0

        root.title("Know Your Alfaisal")
        root.geometry("980x660")
        root.minsize(820, 560)
        self.build_ui()
        self.set_state("offline")
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(POLL_MS, self.poll_events)

    # ------------------------------------------------------------------ layout
    def build_ui(self) -> None:
        pad = {"padx": 5, "pady": 4}
        bar = ttk.Frame(self.root, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text="Server IP").pack(side="left")
        self.host_var = tk.StringVar(value="localhost")
        self.host_entry = ttk.Entry(bar, textvariable=self.host_var, width=15)
        self.host_entry.pack(side="left", **pad)
        ttk.Label(bar, text="Port").pack(side="left")
        self.port_var = tk.StringVar(value="5000")
        self.port_entry = ttk.Entry(bar, textvariable=self.port_var, width=6)
        self.port_entry.pack(side="left", **pad)
        ttk.Label(bar, text="Name").pack(side="left")
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(bar, textvariable=self.name_var, width=12)
        self.name_entry.pack(side="left", **pad)
        self.name_entry.bind("<Return>", lambda _e: self.connect())
        self.connect_btn = ttk.Button(bar, text="Connect", command=self.connect)
        self.connect_btn.pack(side="left", **pad)
        self.disconnect_btn = ttk.Button(bar, text="Disconnect", command=self.disconnect)
        self.disconnect_btn.pack(side="left", **pad)
        self.status = tk.Label(bar, text="", font=("TkDefaultFont", 10, "bold"))
        self.status.pack(side="right")

        body = ttk.PanedWindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8)

        # left: the question, four answer buttons, the result
        left = ttk.Frame(body)
        quizf = ttk.LabelFrame(left, text="Quiz", padding=10)
        quizf.pack(fill="both", expand=True)
        top = ttk.Frame(quizf)
        top.pack(fill="x")
        self.qnum_label = ttk.Label(top, text="Connect, then wait for 3 players",
                                    font=("TkDefaultFont", 11, "bold"))
        self.qnum_label.pack(side="left")
        self.timer_label = tk.Label(top, text="", fg="#B42318", font=("TkDefaultFont", 11, "bold"))
        self.timer_label.pack(side="right")
        self.question_label = ttk.Label(quizf, text="", wraplength=520, justify="left",
                                        font=("TkDefaultFont", 15, "bold"))
        self.question_label.pack(fill="x", pady=(12, 10))

        # Labels used as buttons: on macOS a tk.Button ignores its background colour,
        # and we colour the answers green / red after each question.
        self.answer_btns: dict[str, tk.Label] = {}
        for letter in LETTERS:
            btn = tk.Label(quizf, text=f"{letter})", anchor="w", padx=12, pady=9, bg=NORMAL_BG,
                           relief="ridge", bd=1, font=("TkDefaultFont", 13))
            btn.pack(fill="x", pady=3)
            btn.bind("<Button-1>", lambda _e, l=letter: self.answer(l))
            self.answer_btns[letter] = btn
        self.result_label = tk.Label(quizf, text="", font=("TkDefaultFont", 12, "bold"))
        self.result_label.pack(fill="x", pady=(8, 0))

        # raw protocol view: the same text Wireshark would show
        rawf = ttk.LabelFrame(left, text="Protocol lines  (>> sent   << received)", padding=6)
        rawf.pack(fill="x", pady=(6, 0))
        self.raw = scrolledtext.ScrolledText(rawf, height=6, state="disabled", font=("Courier New", 10))
        self.raw.pack(fill="both", expand=True)
        self.raw.tag_config("out", foreground="#1E4E8C")
        self.raw.tag_config("in", foreground="#1F6F43")
        body.add(left, weight=3)

        # right: scoreboard, buttons, messages from the server
        right = ttk.LabelFrame(body, text="Scoreboard", padding=6)
        self.users_title = ttk.Label(right, text="0 players online")
        self.users_title.pack(anchor="w")
        self.table = ttk.Treeview(right, columns=("rank", "name", "score"), show="headings", height=7)
        for col, title, width in (("rank", "#", 30), ("name", "Player", 120), ("score", "Score", 60)):
            self.table.heading(col, text=title)
            self.table.column(col, width=width, anchor="w")
        self.table.pack(fill="both", expand=True, pady=4)
        self.start_btn = ttk.Button(right, text="Start quiz", command=lambda: self.send_line("START"))
        self.start_btn.pack(fill="x")
        self.refresh_btn = ttk.Button(right, text="Refresh (SCORES)", command=lambda: self.send_line("SCORES"))
        self.refresh_btn.pack(fill="x", pady=(4, 0))
        ttk.Label(right, text="Messages").pack(anchor="w", pady=(10, 2))
        self.info = scrolledtext.ScrolledText(right, height=8, width=34, state="disabled", wrap="word",
                                              font=("TkDefaultFont", 10))
        self.info.pack(fill="both", expand=True)
        self.info.tag_config("time", foreground="#9CA3AF")
        self.info.tag_config("error", foreground="#B42318")
        self.info.tag_config("good", foreground="#1F6F43")
        body.add(right, weight=2)

    # ------------------------------------------------------------- GUI helpers
    def add_info(self, text: str, tag: str = "") -> None:
        self.info.configure(state="normal")
        self.info.insert("end", datetime.datetime.now().strftime("%H:%M  "), "time")
        self.info.insert("end", text + "\n", tag)
        self.info.see("end")
        self.info.configure(state="disabled")

    def add_raw(self, text: str, tag: str) -> None:
        self.raw.configure(state="normal")
        self.raw.insert("end", text + "\n", tag)
        self.raw.see("end")
        self.raw.configure(state="disabled")

    def set_state(self, state: str) -> None:
        """offline | connecting | online"""
        online = state == "online"
        for w in (self.start_btn, self.refresh_btn, self.disconnect_btn):
            w.configure(state="normal" if online else "disabled")
        for w in (self.host_entry, self.port_entry, self.name_entry, self.connect_btn):
            w.configure(state="normal" if state == "offline" else "disabled")
        text, colour = {"offline": ("● Offline", "#B42318"),
                        "connecting": ("● Connecting…", "#B8740E"),
                        "online": (f"● Playing as {self.name}", "#1F6F43")}[state]
        self.status.configure(text=text, fg=colour)

    def reset_quiz_panel(self) -> None:
        self.question_open = False
        self.qnum_label.configure(text="Connect, then wait for 3 players")
        self.question_label.configure(text="")
        self.timer_label.configure(text="")
        self.result_label.configure(text="")
        for letter, btn in self.answer_btns.items():
            btn.configure(text=f"{letter})", bg=NORMAL_BG)
        self.table.delete(*self.table.get_children())
        self.users_title.configure(text="0 players online")

    # ---------------------------------------------------- button handlers (GUI)
    def connect(self) -> None:
        if self.sock is not None:
            return
        host = self.host_var.get().strip() or "localhost"
        self.name = self.name_var.get().strip()
        try:
            port = int(self.port_var.get())
        except ValueError:
            self.add_info("port must be a number", "error")
            return
        if not self.name:
            self.add_info("type a name first", "error")
            return
        self.set_state("connecting")
        threading.Thread(target=self.network_worker, args=(host, port), daemon=True).start()

    def send_line(self, line: str) -> None:
        if self.sock is None:
            return
        try:
            self.sock.sendall((line + "\n").encode())
            self.add_raw(f">> {line}", "out")
        except OSError as exc:
            self.add_info(f"send failed: {exc}", "error")

    def answer(self, letter: str) -> None:
        if not self.question_open or self.my_answer is not None:
            return                                   # no open question, or already answered
        self.my_answer = letter
        self.send_line(f"ANSWER {letter}")
        self.answer_btns[letter].configure(bg=CHOSEN_BG)
        self.result_label.configure(text=f"You answered {letter}. Waiting for the others…", fg="#1E4E8C")

    def disconnect(self) -> None:
        if self.sock is not None:
            self.send_line("QUIT")                   # the server answers BYE and closes

    def on_close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.sendall(b"QUIT\n")
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.root.destroy()

    # ------------------------------------------------ receiver thread (network)
    def network_worker(self, host: str, port: int) -> None:
        try:
            sock = socket.create_connection((host, port), timeout=5)
        except OSError as exc:
            self.events.put(("failed", f"cannot connect to {host}:{port}: {exc}. "
                                       f"Is the server running? Same Wi-Fi?"))
            return
        sock.settimeout(None)
        self.events.put(("connected", sock))
        try:
            with sock.makefile("r", encoding="utf-8", errors="replace", newline="\n") as lines:
                for line in lines:
                    self.events.put(("line", line.rstrip("\n")))
        except OSError:
            pass
        self.events.put(("closed", sock))

    # ------------------------------------------- queue -> widgets (GUI thread)
    def poll_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "connected":
                self.sock = event[1]
                self.logged_in = False
                self.send_line(f"LOGIN {self.name}")
            elif kind == "line":
                self.handle_line(event[1])
            elif kind == "failed":
                self.add_info(event[1], "error")
                self.set_state("offline")
            elif kind == "closed":
                sock = event[1]
                sock.close()
                if sock is self.sock:
                    self.sock = None
                    self.logged_in = False
                    self.reset_quiz_panel()
                    self.add_info("-- disconnected --")
                    self.set_state("offline")
        if self.question_open:                        # countdown
            left = max(0, round(self.deadline - time.time()))
            self.timer_label.configure(text=f"Time left: {left} s")
        self.root.after(POLL_MS, self.poll_events)

    def handle_line(self, line: str) -> None:
        """Turn one protocol line into something on the screen (GUI thread)."""
        self.add_raw(f"<< {line}", "in")
        word, _, rest = line.partition(" ")
        if word == "OK":
            if not self.logged_in:
                self.logged_in = True
                self.set_state("online")
            self.add_info(rest, "good")
        elif word == "ERROR":
            self.add_info(rest, "error")
            if not self.logged_in and self.sock is not None:   # e.g. "name already taken"
                self.add_info("login failed - change the name and press Connect again", "error")
                self.sock.shutdown(socket.SHUT_RDWR)
        elif word == "INFO":
            self.add_info(rest)
        elif word == "QUESTION":
            self.show_question(rest)
        elif word == "RESULT":
            self.show_result(rest)
        elif word == "SCOREBOARD":
            self.show_scoreboard(rest)
        elif word == "GAMEOVER":
            winners, _, points = rest.partition(" ")
            winners = winners.replace(",", ", ")
            self.question_open = False
            self.timer_label.configure(text="")
            self.qnum_label.configure(text="Game over")
            self.question_label.configure(text=f"Winner: {winners} with {points} points!")
            self.add_info(f"game over - winner: {winners} ({points} points)", "good")
            messagebox.showinfo("Game over", f"Winner: {winners}\nPoints: {points}")
        elif word == "BYE":
            self.add_info("server said BYE")
        else:
            self.add_info(line)

    def show_question(self, rest: str) -> None:
        fields = rest.split("|")
        if len(fields) != 8:
            self.add_info("received a badly formatted question", "error")
            return
        number, total, seconds, text, *options = fields
        self.question_open = True
        self.my_answer = None
        self.deadline = time.time() + (int(seconds) if seconds.isdigit() else 20)
        self.qnum_label.configure(text=f"Question {number} of {total}")
        self.question_label.configure(text=text)
        for letter, option in zip(LETTERS, options):
            self.answer_btns[letter].configure(text=f"{letter})  {option}", bg=NORMAL_BG)
        self.result_label.configure(text="Click an answer", fg="#4A5568")

    def show_result(self, rest: str) -> None:
        parts = rest.split()
        if len(parts) != 3:
            self.add_info("received a badly formatted result", "error")
            return
        verdict, score, right = parts
        self.question_open = False
        self.timer_label.configure(text="")
        if right in self.answer_btns:
            self.answer_btns[right].configure(bg=RIGHT_BG)
        if self.my_answer and self.my_answer != right:
            self.answer_btns[self.my_answer].configure(bg=WRONG_BG)
        text, colour = {"CORRECT": ("Correct! +10", "#1F6F43"),
                        "WRONG": (f"Wrong - the answer was {right}", "#B42318"),
                        "TIMEOUT": (f"Time is up - the answer was {right}", "#B42318")}.get(
                            verdict, (verdict, "#4A5568"))
        self.result_label.configure(text=f"{text}    Your score: {score}", fg=colour)

    def show_scoreboard(self, rest: str) -> None:
        entries = [e for e in rest.split(",") if ":" in e]
        self.table.delete(*self.table.get_children())
        for rank, entry in enumerate(entries, start=1):
            name, _, score = entry.partition(":")
            self.table.insert("", "end", values=(rank, f"{name}  (you)" if name == self.name else name, score))
        self.users_title.configure(text=f"{len(entries)} player{'s' if len(entries) != 1 else ''} online")


def main() -> None:
    root = tk.Tk()
    ttk.Style(root).theme_use("clam")
    QuizClientApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
