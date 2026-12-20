import base64
import json
import os
import struct
import threading
import unittest
import urllib.error
from unittest import mock
import zlib

import app as server


def png_chunk(chunk_type, data):
    checksum = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", checksum)


ONE_PIXEL_PNG = (
    server.PNG_SIGNATURE
    + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    + png_chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff\xff"))
    + png_chunk(b"IEND", b"")
)
SECOND_PIXEL_PNG = (
    server.PNG_SIGNATURE
    + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\xff\x00\xff"))
    + png_chunk(b"IEND", b"")
)


def event_payloads(client, event_name):
    return [
        event["args"][0]
        for event in client.get_received()
        if event["name"] == event_name and event["args"]
    ]


class SentenceModeTests(unittest.TestCase):
    def setUp(self):
        server.rooms.clear()
        server.player_rooms.clear()
        self.clients = []
        self.code = None

    def tearDown(self):
        for client in self.clients:
            if client.is_connected():
                client.disconnect()
        server.rooms.clear()
        server.player_rooms.clear()

    def create_players(self):
        host = server.socketio.test_client(
            server.app, flask_test_client=server.app.test_client()
        )
        self.clients.append(host)
        host.emit("create_room")
        created = event_payloads(host, "room_created")
        self.code = created[0]["code"]
        host.emit("join_room", {
            "code": self.code,
            "username": "Artist 0",
            "player_id": "player-0"
        })
        guest = server.socketio.test_client(
            server.app, flask_test_client=server.app.test_client()
        )
        self.clients.append(guest)
        guest.emit("join_room", {
            "code": self.code,
            "username": "Artist 1",
            "player_id": "player-1"
        })
        event_payloads(host, "room_update")
        event_payloads(guest, "room_update")
        return host, guest

    def test_sentence_ui_templates_and_game_script_are_available(self):
        client = server.app.test_client()
        game_response = client.get("/game/ABC123")
        lobby_response = client.get("/room/ABC123")
        script_response = client.get("/static/js/game.js")
        self.assertEqual(game_response.status_code, 200)
        self.assertIn(b'id="phaseProgress"', game_response.data)
        self.assertIn(b'id="sentenceResults"', game_response.data)
        for control in (
            b'id="viewGameReplay"', b'id="replayPrevious"', b'id="replayNext"',
            b'id="replayAll"', b'id="replayPause"', b'id="exitReplay"',
            b'id="replaySummary"', b'id="replayProgress"'
        ):
            self.assertIn(control, game_response.data)
        self.assertIn(b"Cheer on the artist or guess in Classic Mode", game_response.data)
        self.assertEqual(lobby_response.status_code, 200)
        self.assertIn(b"Everyone writes; draw someone else's prompt", lobby_response.data)
        self.assertIn(b'data-avatars="', lobby_response.data)
        self.assertIn(b"pixel-01", lobby_response.data)
        self.assertIn(b"pixel-40", lobby_response.data)
        self.assertIn(b"cat3d-04", lobby_response.data)
        self.assertIn(b'id="manualJudgeForm"', game_response.data)
        self.assertIn(b'id="manualJudgeImage"', game_response.data)
        self.assertEqual(script_response.status_code, 200)
        for control in (b"showReplayItem(replayIndex - 1)", b"showReplayItem(replayIndex + 1)",
                        b"scheduleReplayAdvance()", b"renderReplaySummary()"):
            self.assertIn(control, script_response.data)
        script_response.close()

    def test_server_assigns_a_derangement_for_two_three_and_eight_players(self):
        for player_count in (2, 3, 8):
            player_ids = [f"player-{index}" for index in range(player_count)]
            for _ in range(25):
                assignments = server.assign_prompt_authors(player_ids)
                self.assertEqual(set(assignments), set(player_ids))
                self.assertEqual(set(assignments.values()), set(player_ids))
                self.assertTrue(all(
                    artist_id != author_id
                    for artist_id, author_id in assignments.items()
                ))

    def test_prompt_submissions_are_unique_and_drawing_is_blocked_during_writing(self):
        host, guest = self.create_players()
        room = server.rooms[self.code]
        room["settings"]["mode"] = "sentence"
        room["started"] = True
        room["phase"] = "prompt_submit"
        room["cycle"] = 1
        room["cycle_participants"] = ["player-0", "player-1"]

        host.emit("draw_line", {
            "x1": 0.1, "y1": 0.1, "x2": 0.8, "y2": 0.8,
            "color": "#24233b", "size": 6
        })
        self.assertEqual(room["history"], [])

        host.emit("submit_prompt", {"sentence": "A robot reads a tiny book"})
        self.assertEqual(room["phase"], "prompt_submit")
        self.assertEqual(len(room["prompts"]), 1)
        submitted_events = event_payloads(guest, "prompt_submitted")
        self.assertEqual(len(submitted_events), 1)
        self.assertNotIn("sentence", submitted_events[0])

        guest.emit("submit_prompt", {"sentence": "a robot reads a tiny book!"})
        duplicate_error = event_payloads(guest, "room_error")
        self.assertTrue(any("already submitted" in item["message"] for item in duplicate_error))
        self.assertEqual(len(room["prompts"]), 1)

        host.emit("submit_prompt", {"sentence": "A robot reads a tiny book"})
        repeated_error = event_payloads(host, "room_error")
        self.assertTrue(any("already submitted" in item["message"] for item in repeated_error))
        self.assertEqual(len(room["prompts"]), 1)

        guest.emit("submit_prompt", {"sentence": "A purple whale paints the moon"})
        self.assertEqual(len(room["prompts"]), 2)
        self.assertEqual(room["phase"], "prompt_submit")

    def test_prompt_collection_keeps_writing_open_until_server_finishes_collection(self):
        self.create_players()
        room = server.rooms[self.code]
        room["settings"]["mode"] = "sentence"
        room["started"] = True
        room["phase"] = "prompt_submit"
        room["cycle"] = 1
        room["cycle_participants"] = ["player-0", "player-1"]
        room["game_token"] = "prompt-token"

        with (
            mock.patch.object(server.socketio, "emit"),
            mock.patch.object(server.socketio, "sleep", return_value=None)
        ):
            server.wait_for_sentence_prompts(self.code, "prompt-token", 1)
        self.assertEqual(room["phase"], "prompt_submit")

    def test_reconnect_receives_phase_without_other_players_secret_prompt(self):
        self.create_players()
        room = server.rooms[self.code]
        room["settings"]["mode"] = "sentence"
        room["started"] = True
        room["phase"] = "prompt_submit"
        room["cycle"] = 1
        room["cycle_participants"] = ["player-0", "player-1"]
        room["prompts"] = {"player-0": "A fox rides a bicycle"}

        reconnect = server.socketio.test_client(
            server.app, flask_test_client=server.app.test_client()
        )
        self.clients.append(reconnect)
        reconnect.emit("game_join", {"code": self.code, "player_id": "player-0"})
        requests = event_payloads(reconnect, "prompt_request")
        self.assertEqual(len(requests), 1)
        self.assertTrue(requests[0]["already_submitted"])
        self.assertNotIn("sentence", requests[0])

    def test_only_the_assigned_artist_receives_a_prompt_after_reconnect(self):
        host, guest = self.create_players()
        room = server.rooms[self.code]
        room.update({
            "started": True,
            "phase": "drawing",
            "drawer": "player-0",
            "sentence": "A fox rides a bicycle",
            "current_assignment": {
                "id": "assignment-1",
                "sentence": "A fox rides a bicycle"
            },
            "settings": {**room["settings"], "mode": "sentence"}
        })

        host.emit("game_join", {"code": self.code, "player_id": "player-0"})
        host_prompts = event_payloads(host, "your_prompt")
        self.assertEqual(len(host_prompts), 1)
        self.assertEqual(host_prompts[0]["sentence"], "A fox rides a bicycle")

        guest.emit("game_join", {"code": self.code, "player_id": "player-1"})
        guest_prompts = event_payloads(guest, "your_prompt")
        self.assertEqual(guest_prompts, [])

        room["phase"] = "drawing_review"
        host.emit("game_join", {"code": self.code, "player_id": "player-0"})
        resumed_events = host.get_received()
        resumed_names = [event["name"] for event in resumed_events]
        self.assertLess(resumed_names.index("your_prompt"), resumed_names.index("redraw"))
        self.assertLess(resumed_names.index("redraw"), resumed_names.index("drawing_ended"))

    def test_full_server_cycle_assigns_every_prompt_once_without_self_draws(self):
        for player_count in (2, 3, 8):
            code = f"CYCLE{player_count}"
            player_ids = [f"player-{index}" for index in range(player_count)]
            room = {
                "players": {
                    player_id: {
                        "username": f"Artist {index}",
                        "score": 0,
                        "streak": 0,
                        "avatar": server.AVATARS[index]
                    }
                    for index, player_id in enumerate(player_ids)
                },
                "player_sids": {
                    player_id: f"sid-{index}"
                    for index, player_id in enumerate(player_ids)
                },
                "host": player_ids[0],
                "started": True,
                "finished": False,
                "drawer": None,
                "sentence": None,
                "round": 0,
                "total_rounds": player_count,
                "phase": "prompt_submit",
                "guessed": set(),
                "history": [],
                "time_left": 0,
                "game_token": f"token-{player_count}",
                "cycle": 0,
                "cycle_participants": [],
                "prompts": {},
                "assignments": {},
                "current_assignment": None,
                "drawing_submissions": {},
                "results": [],
                "lock": threading.RLock(),
                "settings": {
                    "mode": "sentence",
                    "rounds": 1,
                    "drawing_time": 20,
                    "prompt_time": 15
                }
            }
            server.rooms[code] = room

            def submit_all_prompts(*_args):
                room["prompts"] = {
                    player_id: f"Scene number {index} is drawn"
                    for index, player_id in enumerate(player_ids)
                }

            with (
                mock.patch.object(server.socketio, "emit") as socket_emit,
                mock.patch.object(server.socketio, "sleep", return_value=None),
                mock.patch.object(
                    server, "wait_for_sentence_prompts", side_effect=submit_all_prompts
                )
            ):
                server.run_sentence_cycle(code, room["game_token"], 1)

            self.assertEqual(set(room["assignments"]), set(player_ids))
            self.assertEqual(len(room["results"]), player_count)
            self.assertEqual(
                {result["prompt"] for result in room["results"]},
                set(room["prompts"].values())
            )
            self.assertEqual(
                {result["author"] for result in room["results"]},
                {f"Artist {index}" for index in range(player_count)}
            )
            self.assertTrue(all(
                result["author"] != result["artist"]
                for result in room["results"]
            ))
            prompt_events = [
                call for call in socket_emit.call_args_list
                if call.args and call.args[0] == "your_prompt"
            ]
            self.assertEqual(len(prompt_events), player_count)
            self.assertTrue(all(
                call.kwargs.get("to") in room["player_sids"].values()
                for call in prompt_events
            ))
            server.rooms.pop(code)

    def test_scored_result_updates_leaderboard_and_serves_saved_png(self):
        self.create_players()
        room = server.rooms[self.code]
        assignment = {
            "id": "scored-assignment",
            "sentence": "A fox rides a bicycle",
            "author": "Artist 1",
            "author_avatar": server.AVATARS[1],
            "artist_id": "player-0",
            "artist": "Artist 0",
            "artist_avatar": server.AVATARS[0]
        }
        room.update({
            "started": True,
            "finished": False,
            "phase": "drawing",
            "drawer": "player-0",
            "current_assignment": assignment,
            "game_token": "score-token",
            "cycle": 1,
            "history": [],
            "settings": {
                **room["settings"],
                "mode": "sentence",
                "drawing_time": 20
            },
            "drawing_submissions": {"scored-assignment": ONE_PIXEL_PNG},
            "results": []
        })

        with (
            mock.patch.object(server.socketio, "emit"),
            mock.patch.object(server.socketio, "sleep", return_value=None),
            mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            mock.patch.object(
                server, "judge_drawing",
                return_value=(1000, "A perfect match.", "AI")
            )
        ):
            server.run_sentence_drawing_round(self.code, "score-token")

        result = room["results"][0]
        self.assertEqual(result["score"], 1000)
        self.assertEqual(result["band"], "Perfect match")
        self.assertEqual(room["players"]["player-0"]["score"], 1000)
        self.assertEqual(room["players"]["player-0"]["streak"], 1)
        self.assertNotIn("image_bytes", server.public_results(room)[0])

        room["finished"] = True
        image_response = server.app.test_client().get(result["image_url"])
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response.data, ONE_PIXEL_PNG)

    def test_completed_replay_data_is_shared_and_each_image_matches_its_prompt(self):
        _host, guest = self.create_players()
        room = server.rooms[self.code]
        room.update({
            "started": True,
            "finished": False,
            "game_token": "replay-token",
            "settings": {**room["settings"], "mode": "sentence"},
            "results": [
                {
                    "id": "result-first",
                    "cycle": 1,
                    "prompt": "A red fox on a bicycle",
                    "author": "Artist 1",
                    "artist": "Artist 0",
                    "score": 810,
                    "band": "Very accurate",
                    "explanation": "The fox and bicycle are recognizable.",
                    "image_url": f"/room/{self.code}/results/result-first.png",
                    "image_bytes": ONE_PIXEL_PNG
                },
                {
                    "id": "result-second",
                    "cycle": 1,
                    "prompt": "A green moon over a lake",
                    "author": "Artist 0",
                    "artist": "Artist 1",
                    "score": 640,
                    "band": "Good match",
                    "explanation": "The moon and lake are both present.",
                    "image_url": f"/room/{self.code}/results/result-second.png",
                    "image_bytes": SECOND_PIXEL_PNG
                }
            ]
        })

        with mock.patch.object(server.socketio, "emit") as socket_emit:
            server.finish_game(self.code, room["game_token"])
        finished_event = next(
            call for call in socket_emit.call_args_list
            if call.args and call.args[0] == "game_over"
        )
        shared_results = finished_event.args[1]["results"]
        self.assertEqual(
            [result["prompt"] for result in shared_results],
            ["A red fox on a bicycle", "A green moon over a lake"]
        )
        self.assertEqual(
            [result["image_url"] for result in shared_results],
            [
                f"/room/{self.code}/results/result-first.png",
                f"/room/{self.code}/results/result-second.png"
            ]
        )
        self.assertTrue(all("image_bytes" not in result for result in shared_results))

        test_client = server.app.test_client()
        first_image = test_client.get(shared_results[0]["image_url"])
        second_image = test_client.get(shared_results[1]["image_url"])
        self.assertEqual(first_image.data, ONE_PIXEL_PNG)
        self.assertEqual(second_image.data, SECOND_PIXEL_PNG)

        guest.emit("game_join", {"code": self.code, "player_id": "player-1"})
        rejoined_game_over = event_payloads(guest, "game_over")
        self.assertEqual(len(rejoined_game_over), 1)
        self.assertEqual(rejoined_game_over[0]["results"], shared_results)

    def test_manual_judging_scores_on_server_and_excludes_artist(self):
        host, guest = self.create_players()
        room = server.rooms[self.code]
        assignment = {
            "id": "manual-assignment",
            "author_id": "player-0",
            "sentence": "A fox rides a bicycle",
            "author": "Artist 0",
            "author_avatar": server.AVATARS[0],
            "artist_id": "player-1",
            "artist": "Artist 1",
            "artist_avatar": server.AVATARS[1]
        }
        room.update({
            "started": True,
            "finished": False,
            "phase": "manual_judging",
            "drawer": "player-1",
            "current_assignment": assignment,
            "manual_judge_id": "player-0",
            "manual_judgment": None,
            "settings": {
                **room["settings"],
                "mode": "sentence",
                "drawing_time": 20
            },
            "drawing_submissions": {"manual-assignment": ONE_PIXEL_PNG},
            "results": []
        })

        guest.emit("submit_manual_score", {
            "assignment_id": assignment["id"],
            "score": 1000,
            "explanation": "Unauthorized artist score"
        })
        self.assertTrue(any(
            "not allowed" in item["message"]
            for item in event_payloads(guest, "room_error")
        ))
        self.assertIsNone(room["manual_judgment"])
        host.emit("submit_manual_score", {
            "assignment_id": assignment["id"],
            "score": 1001,
            "explanation": "Out of range"
        })
        self.assertTrue(any(
            "0 to 1,000" in item["message"]
            for item in event_payloads(host, "room_error")
        ))
        self.assertIsNone(room["manual_judgment"])

        def capture_emit(event, data, to=None, **_kwargs):
            if event == "manual_judge_request":
                self.assertEqual(to, room["player_sids"]["player-0"])
                self.assertIn("image", data)
                host.emit("submit_manual_score", {
                    "assignment_id": assignment["id"],
                    "score": 750,
                    "explanation": "The fox and bicycle are recognizable."
                })

        with (
            mock.patch.object(server.socketio, "emit", side_effect=capture_emit),
            mock.patch.object(server.socketio, "sleep", return_value=None),
            mock.patch.dict(os.environ, {}, clear=True)
        ):
            server.run_sentence_drawing_round(self.code, room["game_token"])

        result = room["results"][0]
        self.assertEqual(result["score"], 750)
        self.assertEqual(result["judge"], "manual")
        self.assertEqual(result["judge_name"], "Artist 0")
        self.assertEqual(room["players"]["player-1"]["score"], 750)
        self.assertEqual(room["players"]["player-0"]["score"], 0)
        self.assertEqual(room["players"]["player-1"]["streak"], 1)

    def test_host_drawing_uses_a_non_artist_manual_judge(self):
        self.create_players()
        room = server.rooms[self.code]
        assignment = {
            "artist_id": "player-0",
            "author_id": "player-1"
        }
        self.assertEqual(server.choose_manual_judge(room, assignment), "player-1")

    def test_drawing_submission_is_png_validated_and_single_use(self):
        host, _guest = self.create_players()
        room = server.rooms[self.code]
        assignment = {
            "id": "assignment-1",
            "sentence": "A fox rides a bicycle",
            "author": "Artist 1",
            "author_avatar": server.AVATARS[1],
            "artist_id": "player-0",
            "artist": "Artist 0",
            "artist_avatar": server.AVATARS[0]
        }
        room.update({
            "started": True,
            "phase": "drawing_review",
            "drawer": "player-0",
            "current_assignment": assignment,
            "settings": {**room["settings"], "mode": "sentence"},
            "drawing_submissions": {}
        })
        self.assertTrue(server.is_valid_png(ONE_PIXEL_PNG))

        host.emit("submit_drawing", {
            "assignment_id": assignment["id"],
            "image": "data:image/png;base64," + base64.b64encode(b"not a png").decode()
        })
        self.assertEqual(room["drawing_submissions"], {})

        host.emit("submit_drawing", {
            "assignment_id": assignment["id"],
            "image": "data:image/png;base64," + base64.b64encode(ONE_PIXEL_PNG).decode(),
            "score": 1000
        })
        self.assertEqual(room["drawing_submissions"][assignment["id"]], ONE_PIXEL_PNG)
        self.assertEqual(room["players"]["player-0"]["score"], 0)
        host.emit("submit_drawing", {
            "assignment_id": assignment["id"],
            "image": "data:image/png;base64," + base64.b64encode(ONE_PIXEL_PNG).decode()
        })
        self.assertEqual(len(room["drawing_submissions"]), 1)

    def test_scoring_fallback_is_bounded_and_ai_perfect_is_exactly_one_thousand(self):
        history = [{
            "x1": 0.1, "y1": 0.1, "x2": 0.7, "y2": 0.7, "color": "#222222"
        }]
        with mock.patch.dict(os.environ, {}, clear=True):
            score, explanation, judge = server.judge_drawing(
                "A fox rides a bicycle", ONE_PIXEL_PNG, history
            )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 99)
        self.assertIn("not a semantic accuracy score", explanation)
        self.assertEqual(judge, "effort fallback")
        self.assertEqual(server.fallback_drawing_score([])[0], 0)

        response_body = json.dumps({
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "score": 875,
                        "perfect_match": True,
                        "explanation": "All requested elements are clearly shown."
                    })
                }
            }]
        }).encode()
        response = mock.MagicMock()
        response.read.return_value = response_body
        response.__enter__.return_value = response
        with (
            mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            mock.patch("app.urllib.request.urlopen", return_value=response)
        ):
            score, _explanation, judge = server.judge_drawing(
                "A fox rides a bicycle", ONE_PIXEL_PNG, history
            )
        self.assertEqual(score, 1000)
        self.assertEqual(judge, "AI")
        self.assertEqual(server.score_band(score), "Perfect match")

        with (
            mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            mock.patch("app.urllib.request.urlopen", side_effect=urllib.error.URLError("offline")),
            mock.patch.object(server.app.logger, "warning")
        ):
            fallback_score, explanation, judge = server.judge_drawing(
                "A fox rides a bicycle", ONE_PIXEL_PNG, history
            )
        self.assertLessEqual(fallback_score, 99)
        self.assertIn("not a semantic accuracy score", explanation)
        self.assertEqual(judge, "effort fallback")

    def test_classic_turn_loop_and_replay_state_remain_intact(self):
        host, _guest = self.create_players()
        room = server.rooms[self.code]
        room.update({
            "started": True,
            "finished": False,
            "game_token": "classic-token",
            "total_rounds": 2,
            "settings": {
                **room["settings"],
                "mode": "classic",
                "rounds": 1,
                "prompt_time": 15
            }
        })

        def choose_word(code, _token, _seconds):
            server.rooms[code]["word"] = "Pizza"

        with (
            mock.patch.object(server.socketio, "emit") as socket_emit,
            mock.patch.object(server.socketio, "sleep", return_value=None),
            mock.patch.object(server, "wait_for_word_selection", side_effect=choose_word),
            mock.patch.object(server, "run_drawing_round") as draw_round
        ):
            server.run_turns(self.code, "classic-token")

        self.assertTrue(room["finished"])
        self.assertEqual(room["phase"], "finished")
        self.assertEqual(room["round"], 2)
        self.assertEqual(draw_round.call_count, 2)
        game_over = [
            call for call in socket_emit.call_args_list
            if call.args and call.args[0] == "game_over"
        ]
        self.assertEqual(len(game_over), 1)
        self.assertEqual(game_over[0].args[1]["results"], [])

        room["finished"] = True
        room["started"] = False
        room["cycle"] = 1
        room["prompts"] = {"player-0": "old prompt"}
        room["assignments"] = {"player-0": {"id": "old assignment"}}
        room["current_assignment"] = {"id": "old assignment"}
        room["results"] = [{"id": "old result"}]
        room["drawing_submissions"] = {"old assignment": ONE_PIXEL_PNG}
        room["manual_judge_id"] = "player-1"
        room["manual_judgment"] = {"score": 700, "explanation": "old score"}
        for player in room["players"].values():
            player["score"] = 900
        host.emit("replay_game")
        self.assertFalse(room["finished"])
        self.assertEqual(room["phase"], "lobby")
        self.assertEqual(room["cycle"], 0)
        self.assertEqual(room["prompts"], {})
        self.assertEqual(room["assignments"], {})
        self.assertIsNone(room["current_assignment"])
        self.assertEqual(room["results"], [])
        self.assertEqual(room["drawing_submissions"], {})
        self.assertIsNone(room["manual_judge_id"])
        self.assertIsNone(room["manual_judgment"])
        self.assertTrue(all(player["score"] == 0 for player in room["players"].values()))


if __name__ == "__main__":
    unittest.main()
