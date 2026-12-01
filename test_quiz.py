"""
tests/test_quiz.py - a test script that connects fake players to the server
==========================================================================
Starts server.py on port 5099, connects 3+ fake players over TCP and checks
every reply. Takes about one minute (one question waits the full 20 s).

Run from the project folder:
    python tests/test_quiz.py
"""
import os
import socket
import subprocess
import sys
import time

PORT = 5099
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = []


class FakePlayer:
    def __init__(self) -> None:
        self.sock = socket.create_connection(("localhost", PORT), timeout=30)
        self.lines = self.sock.makefile("r", encoding="utf-8", newline="\n")
        self.read_until("INFO")                        # the welcome line

    def send(self, text: str) -> None:
        self.sock.sendall((text + "\n").encode())

    def read_until(self, start: str) -> str | None:
        """Read lines until one starts with `start`. None if the server closed or went quiet."""
        try:
            for line in self.lines:
                if line.startswith(start):
                    return line.strip()
        except OSError:
            pass
        return None

    def close(self) -> None:
        self.lines.close()
        self.sock.close()


def check(name: str, passed) -> None:
    results.append(bool(passed))
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def run_tests() -> None:
    # 1. three players log in at the same time
    players = [FakePlayer() for _ in range(3)]
    for p, name in zip(players, ("tala", "joud", "sara")):
        p.send(f"LOGIN {name}")
    check("3 clients connect and log in", all(p.read_until("OK") for p in players))
    tala, joud, sara = players

    # 2. a name that is taken
    extra = FakePlayer()
    extra.send("LOGIN joud")
    check("Duplicate name rejected", extra.read_until("ERROR") == "ERROR name already taken")

    # 3. a command before LOGIN
    extra.send("SCORES")
    check("Command before LOGIN rejected", extra.read_until("ERROR") == "ERROR login first: LOGIN <name>")
    extra.close()

    # 4. the status command lists everyone (the server also pushes a SCOREBOARD
    #    whenever someone joins, so read until one lists all three)
    tala.send("SCORES")
    board = None
    for _ in range(5):
        board = tala.read_until("SCOREBOARD")
        if board and all(n in board for n in ("tala", "joud", "sara")):
            break
    check("SCORES lists all 3 players", board and all(n in board for n in ("tala", "joud", "sara")))

    # 5. bad input never crashes the server
    joud.send("HELLO WORLD")
    r1 = joud.read_until("ERROR")
    joud.sock.sendall(b"\xff\xfe garbage bytes\n")
    r2 = joud.read_until("ERROR")
    joud.send("ANSWER Z")
    r3 = joud.read_until("ERROR")
    check("Unknown command, garbage bytes and ANSWER Z all get ERROR", r1 and r2 and r3)

    # 6. answering before the quiz starts
    joud.send("ANSWER A")
    check("ANSWER before the quiz is rejected", joud.read_until("ERROR") == "ERROR no question is open for you right now")

    # 7. START: everyone gets the same question
    tala.send("START")
    questions = [p.read_until("QUESTION") for p in players]
    first = questions[0] or ""
    check("All 3 players get the same QUESTION", len(set(questions)) == 1 and first.startswith("QUESTION 1|10|20|"))

    # 8. one right, one wrong, one silent; a second answer is refused
    tala.send("ANSWER B")
    joud.send("ANSWER C")
    tala.read_until("OK")
    joud.read_until("OK")
    tala.send("ANSWER A")
    check("Second answer to the same question rejected", tala.read_until("ERROR") == "ERROR you already answered this question")
    got = [p.read_until("RESULT") for p in players]          # sara never answers: waits 20 s
    check("RESULT correct / wrong / timeout", got == ["RESULT CORRECT 10 B", "RESULT WRONG 0 B", "RESULT TIMEOUT 0 B"])
    check("Live SCOREBOARD after the question", joud.read_until("SCOREBOARD") == "SCOREBOARD tala:10,joud:0,sara:0")

    # 9. sudden disconnect: close sara's socket without QUIT
    sara.close()
    check("Sudden disconnect: others are told", tala.read_until("INFO sara left") is not None)
    check("Quiz continues for the others", all(p.read_until("QUESTION 2|") for p in (tala, joud)))

    # 10. clean QUIT
    joud.send("QUIT")
    check("QUIT gets BYE", joud.read_until("BYE") is not None)
    joud.close()
    check("Server keeps running after QUIT", tala.read_until("INFO joud left") is not None)

    # 11. tala answers the rest; the winner is announced
    tala.send("ANSWER A")
    over = None
    for line in tala.lines:
        if line.startswith("QUESTION"):
            tala.send("ANSWER A")
        if line.startswith("GAMEOVER"):
            over = line.strip()
            break
    check("GAMEOVER announces the winner", over is not None and over.startswith("GAMEOVER tala"))

    # 12. a new player can still join
    late = FakePlayer()
    late.send("LOGIN reem")
    check("Server accepts new players after the game", late.read_until("OK") is not None)
    late.close()
    tala.close()


def main() -> None:
    server = subprocess.Popen([sys.executable, "server.py", str(PORT)], cwd=PROJECT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)                                     # give the server a moment to start
    try:
        run_tests()
    finally:
        server.terminate()
    print(f"\n{sum(results)}/{len(results)} checks passed")


if __name__ == "__main__":
    main()
