pip install -r requirements.txt
python app.py   ->  http://127.0.0.1:5000

Each room keeps the original animal icons and adds 40 pixel-art avatars, four 3D-style cat portraits, and a random avatar option. During a match, the live leaderboard shows a top-three podium, score changes, rank movement, and guess streaks. Classic and Sentence modes share the same avatar and leaderboard system.

Sentence Mode runs a prompt relay each round: every connected player submits one unique sentence, the server assigns each submitted sentence to exactly one different player, and artists draw only their assigned sentence. Results show the prompt author, artist, drawing, score, and judging explanation.

For AI drawing judging, set `OPENAI_API_KEY` in the server environment. `OPENAI_MODEL` is optional and defaults to `gpt-4o-mini`. The server sends each assigned sentence and submitted drawing to the configured OpenAI vision model. The API key is never sent to clients. Without a key, or if AI judging fails, the host manually scores each drawing against its prompt. If the host drew that entry, its prompt author reviews it instead, so players cannot score their own drawings. Manual scores include an explanation and are validated and applied by the server. If no eligible reviewer submits a score within 90 seconds, the game uses a clearly labeled drawing-effort estimate capped at 99 points; this timeout fallback does not measure prompt accuracy.
