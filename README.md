# Know Your Alfaisal

A live multiplayer trivia game about Alfaisal University – SE239 Network Programming project (Topic 2.6, Simple Quiz System).
One Python server sends multiple-choice questions to 3 or more players over TCP sockets, collects their answers and keeps score. Players use a Tkinter GUI.

## Team

| Name | Student ID | Role |
|---|---|---|
| Joud Alahmadi | 202502513 | Client Lead, Messages & Data Lead |
| Tala Alhussain | 202503421 | Server Lead, Testing & Demo Lead |

## Requirements

Python 3.10 or newer. Tkinter comes with Python on Windows and macOS. On Linux: `sudo apt install python3-tk`.

## How to run

```
python server.py          # terminal 1 (port 5000). It prints the IP other laptops should use.
python client_gui.py      # one window per player (open 3 or more)
```

1. In each window type the **Server IP** (`localhost` on the same laptop, or the IP the server printed), a **Name**, then press **Connect**.
2. When 3 or more players are online, anyone presses **Start quiz**.
3. Click A, B, C or D to answer. The scoreboard updates after every question.
4. Press **Disconnect** (or close the window) to leave. Stop the server with **Ctrl+C**.

If Windows asks about the firewall, allow Python on private networks.

## Test script

```
python tests/test_quiz.py     # starts the server on port 5099 and connects fake players (about 1 minute)
```

## Files

| File | What it is |
|---|---|
| `server.py` | Server: accept loop, one thread per player, quiz thread, scoring |
| `client_gui.py` | Player program with a Tkinter GUI |
| `questions.txt` | 10 questions, one per line: `question\|A\|B\|C\|D\|right letter` |
| `tests/test_quiz.py` | Test script with fake players |
| `docs/message_format.md` | Every message type |
| `docs/test_plan.md` | What we tested and what happened |
