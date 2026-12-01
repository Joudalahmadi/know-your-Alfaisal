# Know Your Alfaisal – Test Plan and Results

`python tests/test_quiz.py` starts the server and connects fake players over TCP. **Last run: 16/16 checks passed.**
Rows 16–18 are checked by hand with the GUI.

| # | What we tried | What we expected | What happened |
|---|---|---|---|
| 1 | 3 clients connect and log in at the same time | All get `OK` | Pass |
| 2 | 4th client logs in as `joud` (name in use) | `ERROR name already taken` | Pass |
| 3 | `SCORES` before logging in | `ERROR login first: LOGIN <name>` | Pass |
| 4 | Player sends `SCORES` | `SCOREBOARD` lists all 3 players | Pass |
| 5 | `HELLO WORLD`, raw garbage bytes, `ANSWER Z` | `ERROR` each time; server keeps running | Pass |
| 6 | `ANSWER A` before the quiz starts | `ERROR no question is open for you right now` | Pass |
| 7 | `START` with 3 players | All 3 get the identical `QUESTION 1` with the 20 s limit | Pass |
| 8 | A player answers twice | `ERROR you already answered this question` | Pass |
| 9 | One right, one wrong, one no answer | `RESULT CORRECT 10 B`, `RESULT WRONG 0 B`, `RESULT TIMEOUT 0 B` | Pass |
| 10 | The question closes | Updated `SCOREBOARD` sent to everyone | Pass |
| 11 | One client's socket closed suddenly mid-quiz | Others get `INFO sara left…` | Pass |
| 12 | Quiz after the disconnect | Question 2 still reaches the others | Pass |
| 13 | Player sends `QUIT` | Gets `BYE`; others told; server keeps running | Pass |
| 14 | Last player finishes the quiz | `GAMEOVER tala …` | Pass |
| 15 | New player joins after the game | `OK` | Pass |
| 16 | 3 GUI clients on different laptops, same Wi-Fi | All play the same quiz | not tested;no other laptops were availabe so all the clients ran on Mac |
| 17 | Close a GUI window with X mid-question | Others see the player leave; quiz continues | Pass |
| 18 | Ctrl+C on the server with clients connected | Clients get `INFO the server is shutting down` and show "disconnected" | Pass |

