# wxsignals data branch

Append-only signal log for <https://github.com/jgms202/wxsignals>.

- `log/signals/YYYY-MM-DD.csv`: every signal, written before its outcome exists. Rows are only appended. A correction is a new row whose `supersedes` names the old `signal_id`.
- `log/scores/YYYY-MM-DD.csv`: paper P&L per scored signal, by delivery day. Written once.
- `log/hashes.json`: SHA-256 of every signal file.
- `log/status.json`: state of the last forecast runs.

The commit history of this branch is the timestamp for each signal. Research only; not investment advice.
Contains BMRS data © Elexon Limited copyright and database right. Contains modified ECMWF data.
