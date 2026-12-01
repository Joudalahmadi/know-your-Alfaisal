# Know Your Alfaisal – Message Format

Every message is **one line of text ending in `\n`**: `COMMAND [arguments]`.
The receiver reads it with `readline()` and splits it with `partition(" ")`.
Inside a `QUESTION`, fields are separated by `|` so the question text can contain spaces.

| Message | Sent by | Meaning |
|---|---|---|
| `LOGIN <name>` | Client → Server | Join with a name (1–12 letters, digits or `_`). Reply: `OK` or `ERROR` (name taken / invalid). |
| `START` | Client → Server | Start the quiz. Accepted only with 3+ players and no quiz running. |
| `ANSWER <A/B/C/D>` | Client → Server | Answer to the open question. Reply: `OK`, or `ERROR` (bad letter, already answered, no open question). |
| `SCORES` | Client → Server | Ask for the scoreboard. Reply: `SCOREBOARD`. |
| `QUIT` | Client → Server | Leave. Reply: `BYE`, then the server closes the connection and tells the others. |
| `OK <text>` | Server → Client | The last request was accepted. |
| `ERROR <reason>` | Server → Client | The last request was rejected; the connection stays open. |
| `INFO <text>` | Server → everyone | Notice: welcome, player joined/left, waiting for players, server shutting down. |
| `QUESTION <n>\|<total>\|<seconds>\|<text>\|<A>\|<B>\|<C>\|<D>` | Server → everyone | A new question, sent to every player at once, with its time limit. |
| `RESULT <CORRECT/WRONG/TIMEOUT> <score> <right letter>` | Server → each player | Sent when the question closes (everyone answered or time is up). Correct = +10 points. |
| `SCOREBOARD <name>:<score>,...` | Server → client(s) | Online players, highest score first. Reply to `SCORES`, and sent to everyone after a join, a leave and each question. |
| `GAMEOVER <winner(s)> <points>` | Server → everyone | The quiz is over; ties list every winner, separated by commas. |
| `BYE <text>` | Server → Client | Reply to `QUIT`. |

## Example

```
S→C  INFO Welcome to Know Your Alfaisal! Send LOGIN <name>
C→S  LOGIN joud
S→C  OK logged in as joud
S→*  INFO joud joined the game (3 online)
S→*  SCOREBOARD joud:0,sara:0,tala:0
C→S  START
S→C  OK quiz starting
S→*  QUESTION 1|10|20|In which year was Alfaisal University founded?|1998|2002|2008|2011
C→S  ANSWER B
S→C  OK answer B received
S→C  RESULT CORRECT 10 B
S→*  SCOREBOARD joud:10,sara:0,tala:0
S→*  GAMEOVER joud 60
C→S  QUIT
S→C  BYE thanks for playing
```
