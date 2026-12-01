"""
Know Your Alfaisal - quiz server (SE239 course project, topic 2.6)
==================================================================
A live trivia game about Alfaisal University. The server sends the same
question to every player, collects one answer from each, and keeps score.

Run:
    python server.py            # port 5000
    python server.py 6000       # another port
Stop with Ctrl+C.

Protocol (one line of text per message, ending in "\\n")
    LOGIN <name>    -> OK ... | ERROR <reason>
    START           -> OK ...  then QUESTION to everyone (needs 3+ players)
    ANSWER <A-D>    -> OK ... | ERROR <reason>
    SCORES          -> SCOREBOARD <name>:<score>,...
    QUIT            -> BYE
    Server to everyone:
        INFO <text>                                  someone joined / left, notices
        QUESTION <n>|<total>|<seconds>|<text>|<A>|<B>|<C>|<D>
        RESULT <CORRECT|WRONG|TIMEOUT> <score> <right letter>   (to each player)
        SCOREBOARD <name>:<score>,...                after join, leave, each question
        GAMEOVER <winner(s)> <points>

Threads in this program
    main thread      waits in accept() and starts one handler thread per client
    handler threads  one per client: read a line, act on it, reply
    quiz thread      started by START: sends questions, waits, scores
All shared data (self.clients, scores, the open question) is protected by
self.clients_lock.

Team:
  Joud Alahmadi  (202502513) - Client Lead, Messages & Data Lead
  Tala Alhussain (202503421) - Server Lead, Testing & Demo Lead
"""
import datetime
import re
import socket
import sys
import threading
import time

HOST = ""                     # all interfaces, so other laptops can join
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
MIN_PLAYERS = 3
QUESTION_TIME = 20            # seconds per question
POINTS = 10                   # points for a correct answer
NAME_RULE = re.compile(r"[A-Za-z0-9_]{1,12}")
LETTERS = ("A", "B", "C", "D")


def log(text: str) -> None:
    stamp = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"{stamp}  {text}", flush=True)


def my_addresses() -> list[str]:
    """This laptop's IPv4 addresses, so we can tell other laptops where to connect."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))           # sends nothing; asks the OS which address it would use
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    return [a for a in found if not a.startswith("127.")]


def load_questions(filename: str) -> list[dict]:
    """Read lines 'question|A|B|C|D|right letter'. Lines starting with # are skipped."""
    questions = []
    with open(filename, encoding="utf-8") as f:
        for line in f:
            parts = [p.strip() for p in line.strip().split("|")]
            if line.startswith("#") or len(parts) != 6 or parts[5] not in LETTERS:
                continue
            questions.append({"text": parts[0], "options": parts[1:5], "right": parts[5]})
    return questions


class Client:
    def __init__(self, conn: socket.socket, addr) -> None:
        self.conn, self.addr = conn, addr
        self.name: str | None = None               # set after a good LOGIN
        self.key = f"{addr[0]}:{addr[1]}"
        self.score = 0
        self.answer: str | None = None             # answer to the open question, or None
        self.send_lock = threading.Lock()          # two threads must not write to one socket at once

    def send(self, text: str) -> None:
        with self.send_lock:
            self.conn.sendall((text + "\n").encode())


class QuizServer:
    def __init__(self, questions: list[dict]) -> None:
        self.questions = questions
        self.running = True
        self.clients: dict[str, Client] = {}       # logged-in name -> Client (shared by all threads)
        self.connections: dict[str, Client] = {}   # every open connection, logged in or not
        self.clients_lock = threading.Lock()
        self.quiz_running = False                  # these four are only changed inside clients_lock
        self.question_open = False
        self.round_players: set[str] = set()       # who received the open question

    # --------------------------------------------------- sending to clients
    def broadcast(self, text: str) -> None:
        """Send one line to every logged-in client (copy the list, then send without the lock)."""
        with self.clients_lock:
            targets = list(self.clients.values())
        for client in targets:
            try:
                client.send(text)
            except OSError:
                pass                                # that client is gone; its own thread cleans up

    def scoreboard(self) -> str:
        """'tala:20,joud:10' - highest score first. Call while holding clients_lock."""
        ranked = sorted(self.clients.values(), key=lambda c: (-c.score, c.name))
        return "SCOREBOARD " + ",".join(f"{c.name}:{c.score}" for c in ranked)

    def broadcast_scoreboard(self) -> None:
        with self.clients_lock:
            line = self.scoreboard()
        self.broadcast(line)

    # --------------------------------------------------- one thread per client
    def handle(self, conn: socket.socket, addr) -> None:
        client = Client(conn, addr)
        with self.clients_lock:
            self.connections[client.key] = client
        log(f"connection from {client.key}")
        try:
            client.send("INFO Welcome to Know Your Alfaisal! Send LOGIN <name>")
            with conn, conn.makefile("r", encoding="utf-8", errors="replace", newline="\n") as lines:
                for line in lines:
                    text = line.strip()
                    if not text:
                        continue
                    log(f"<< {client.name or client.key}: {text}")
                    command, _, rest = text.partition(" ")
                    command = command.upper()

                    if command == "LOGIN":
                        self.do_login(client, rest.strip())
                    elif command == "QUIT":
                        client.send("BYE thanks for playing")
                        break
                    elif not client.name:
                        client.send("ERROR login first: LOGIN <name>")
                    elif command == "START":
                        self.do_start(client)
                    elif command == "ANSWER":
                        self.do_answer(client, rest.strip().upper())
                    elif command == "SCORES":
                        with self.clients_lock:
                            line_out = self.scoreboard()
                        client.send(line_out)
                    else:
                        client.send("ERROR unknown command (LOGIN, START, ANSWER, SCORES, QUIT)")
        except OSError:
            log(f"{client.name or client.key} dropped the connection")
        finally:
            with self.clients_lock:
                self.connections.pop(client.key, None)
                if client.name:
                    self.clients.pop(client.name, None)
                count = len(self.clients)
            if client.name:
                log(f"{client.name} left ({count} online)")
                self.broadcast(f"INFO {client.name} left the game ({count} online)")
                self.broadcast_scoreboard()
            else:
                log(f"finished {client.key}")

    def do_login(self, client: Client, name: str) -> None:
        if client.name:
            client.send("ERROR you are already logged in")
            return
        if not NAME_RULE.fullmatch(name):
            client.send("ERROR name must be 1 to 12 letters, digits or _")
            return
        with self.clients_lock:
            taken = name in self.clients
            if not taken:
                self.clients[name] = client
                client.name = name
            count = len(self.clients)
            quiz_running = self.quiz_running
        if taken:
            client.send("ERROR name already taken")
            return
        log(f"{name} logged in ({count} online)")
        client.send(f"OK logged in as {name}")
        self.broadcast(f"INFO {name} joined the game ({count} online)")
        if quiz_running:
            client.send("INFO a quiz is running - you will get the next question")
        elif count >= MIN_PLAYERS:
            self.broadcast("INFO enough players - press Start quiz")
        else:
            self.broadcast(f"INFO waiting for players: {count}/{MIN_PLAYERS}")
        self.broadcast_scoreboard()

    def do_start(self, client: Client) -> None:
        with self.clients_lock:
            if self.quiz_running:
                error = "the quiz has already started"
            elif len(self.clients) < MIN_PLAYERS:
                error = f"need at least {MIN_PLAYERS} players (now {len(self.clients)})"
            else:
                error = None
                self.quiz_running = True
                for c in self.clients.values():
                    c.score = 0
        if error:
            client.send(f"ERROR {error}")
            return
        client.send("OK quiz starting")
        log(f"{client.name} started the quiz")
        threading.Thread(target=self.run_quiz, daemon=True).start()

    def do_answer(self, client: Client, letter: str) -> None:
        if letter not in LETTERS:
            client.send("ERROR answer must be A, B, C or D")
            return
        with self.clients_lock:
            if not self.question_open or client.name not in self.round_players:
                error = "no question is open for you right now"
            elif client.answer is not None:
                error = "you already answered this question"
            else:
                error = None
                client.answer = letter
        if error:
            client.send(f"ERROR {error}")
        else:
            client.send(f"OK answer {letter} received")

    # --------------------------------------------------- the quiz thread
    def run_quiz(self) -> None:
        total = len(self.questions)
        self.broadcast(f"INFO the quiz begins: {total} questions, {QUESTION_TIME} seconds each")
        time.sleep(1)
        for number, q in enumerate(self.questions, start=1):
            with self.clients_lock:
                if not self.running or not self.clients:
                    break
                for c in self.clients.values():
                    c.answer = None
                self.round_players = set(self.clients)     # late joiners wait for the next question
                self.question_open = True
            fields = [str(number), str(total), str(QUESTION_TIME), q["text"]] + q["options"]
            self.broadcast("QUESTION " + "|".join(fields))

            # wait until everyone in this round answered, or the time is up
            deadline = time.time() + QUESTION_TIME
            while self.running and time.time() < deadline:
                with self.clients_lock:
                    waiting = [n for n in self.round_players
                               if n in self.clients and self.clients[n].answer is None]
                if not waiting:
                    break
                time.sleep(0.2)

            # score the round (inside the lock), then send results (outside it)
            results = []
            with self.clients_lock:
                self.question_open = False
                for name in self.round_players:
                    c = self.clients.get(name)
                    if c is None:
                        continue                            # left during the question
                    if c.answer == q["right"]:
                        c.score += POINTS
                        verdict = "CORRECT"
                    elif c.answer is None:
                        verdict = "TIMEOUT"
                    else:
                        verdict = "WRONG"
                    results.append((c, verdict, c.score))
            for c, verdict, score in results:
                try:
                    c.send(f"RESULT {verdict} {score} {q['right']}")
                except OSError:
                    pass
            log(f"question {number} closed: " + ", ".join(f"{c.name}={v}" for c, v, _ in results))
            self.broadcast_scoreboard()
            time.sleep(2)

        with self.clients_lock:
            if self.clients:
                best = max(c.score for c in self.clients.values())
                winners = ",".join(sorted(n for n, c in self.clients.items() if c.score == best))
            else:
                best, winners = 0, "nobody"
            self.quiz_running = False
        self.broadcast(f"GAMEOVER {winners} {best}")
        self.broadcast("INFO press Start quiz to play again")
        log(f"quiz over - winner(s): {winners} with {best} points")

    # --------------------------------------------------- start / stop
    def serve(self) -> None:
        srv = socket.create_server((HOST, PORT))
        srv.settimeout(0.5)                  # wake up twice a second so Ctrl+C works on Windows too
        log(f"Know Your Alfaisal server listening on port {PORT} ({len(self.questions)} questions)")
        for a in my_addresses():
            log(f"other laptops connect to {a}:{PORT}   (this laptop: localhost)")
        try:
            with srv:
                while True:
                    try:
                        conn, addr = srv.accept()
                    except TimeoutError:
                        continue
                    conn.settimeout(None)
                    threading.Thread(target=self.handle, args=(conn, addr), daemon=True).start()
        except KeyboardInterrupt:
            log("Ctrl+C - stopping the server")
        self.stop()

    def stop(self) -> None:
        self.running = False
        self.broadcast("INFO the server is shutting down. Goodbye!")
        with self.clients_lock:
            conns = list(self.connections.values())
        for c in conns:
            try:
                c.conn.shutdown(socket.SHUT_RDWR)    # wakes its handler thread, which cleans up
            except OSError:
                pass
        log("server stopped")


def main() -> None:
    questions = load_questions("questions.txt")
    if not questions:
        print("No valid questions in questions.txt")
        return
    QuizServer(questions).serve()


if __name__ == "__main__":
    main()
