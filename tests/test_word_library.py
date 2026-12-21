import unittest
from unittest import mock

import app as server


class WordLibraryTests(unittest.TestCase):
    def test_library_has_at_least_500_unique_words_across_requested_categories(self):
        self.assertGreaterEqual(len(server.WORDS), 500)
        self.assertGreaterEqual(len(server.WORDS), 3 * 8 * 5)
        normalized_words = [" ".join(word.casefold().split()) for word in server.WORDS]
        self.assertEqual(len(normalized_words), len(set(normalized_words)))
        self.assertEqual(
            set(server.WORD_CATEGORIES),
            {
                "animals", "food", "objects", "technology", "nature",
                "sports", "places", "vehicles", "professions", "activities"
            }
        )

    def test_library_builder_removes_case_and_spacing_duplicates(self):
        words = server.build_word_library({
            "first": "Apple | ice cream",
            "second": " apple  | ICE   CREAM | Pear "
        })

        self.assertEqual(words, ["Apple", "Ice Cream", "Pear"])

    def test_classic_turns_use_unique_options_for_two_four_and_eight_players(self):
        for player_count in (2, 4, 8):
            with self.subTest(player_count=player_count):
                code = f"WORDS{player_count}"
                game_token = f"token-{player_count}"
                player_ids = [f"player-{index}" for index in range(player_count)]
                room = {
                    "players": {
                        player_id: {"username": f"Artist {index}"}
                        for index, player_id in enumerate(player_ids)
                    },
                    "player_sids": {player_id: f"sid-{index}"
                                    for index, player_id in enumerate(player_ids)},
                    "game_token": game_token,
                                    "total_rounds": player_count * 5,
                    "word_pool": [],
                    "settings": {
                        "mode": "classic",
                        "rounds": 5,
                        "prompt_time": 10,
                        "drawing_time": 30
                    }
                }
                server.rooms[code] = room
                self.addCleanup(server.rooms.pop, code, None)
                server.refill_word_pool(room)
                offered_words = []
                selected_words = []

                def choose_word(room_code, _token, _seconds):
                    choices = server.rooms[room_code]["choices"]
                    self.assertEqual(len(choices), 3)
                    self.assertEqual(len(choices), len(set(choices)))
                    offered_words.extend(choices)
                    selected_words.append(choices[0])
                    server.rooms[room_code]["word"] = choices[0]

                with (
                    mock.patch.object(server.socketio, "emit") as socket_emit,
                    mock.patch.object(server.socketio, "sleep"),
                    mock.patch.object(server, "wait_for_word_selection",
                                      side_effect=choose_word),
                    mock.patch.object(server, "run_drawing_round") as draw_round,
                    mock.patch.object(server, "finish_game")
                ):
                    server.run_turns(code, game_token)

                self.assertEqual(draw_round.call_count, player_count * 5)
                self.assertEqual(len(selected_words), player_count * 5)
                self.assertEqual(len(offered_words), len(set(offered_words)))
                self.assertEqual(len(selected_words), len(set(selected_words)))
                option_events = [
                    call for call in socket_emit.call_args_list
                    if call.args and call.args[0] == "word_options"
                ]
                self.assertEqual(len(option_events), player_count * 5)
                self.assertCountEqual(
                    [call.kwargs["to"] for call in option_events],
                    [room["player_sids"][player_id]
                     for player_id in player_ids for _ in range(5)]
                )

    def test_pool_refills_only_after_all_words_have_been_offered(self):
        room = {"word_pool": []}
        with (
            mock.patch.object(server, "WORDS", ["Apple", "Bread", "Cloud", "Drum"]),
            mock.patch.object(server.random, "shuffle")
        ):
            first_batch = server.draw_word_choices(room, 3)
            final_word = server.draw_word_choices(room, 3)
            second_cycle = server.draw_word_choices(room, 3)

        self.assertEqual(len(first_batch), 3)
        self.assertEqual(len(final_word), 1)
        self.assertEqual(set(first_batch + final_word), {"Apple", "Bread", "Cloud", "Drum"})
        self.assertEqual(len(second_cycle), 3)
        self.assertEqual(len(room["word_pool"]), 1)

    def test_word_pools_are_isolated_between_rooms(self):
        first_room = {"word_pool": []}
        second_room = {"word_pool": []}
        with (
            mock.patch.object(server, "WORDS", ["Apple", "Bread", "Cloud", "Drum"]),
            mock.patch.object(server.random, "shuffle")
        ):
            server.draw_word_choices(first_room, 1)
            untouched_second_pool = list(second_room["word_pool"])
            server.draw_word_choices(first_room, 1)
            self.assertEqual(second_room["word_pool"], untouched_second_pool)
            server.draw_word_choices(second_room, 1)

        self.assertIsNot(first_room["word_pool"], second_room["word_pool"])
        self.assertEqual(len(first_room["word_pool"]), 2)
        self.assertEqual(len(second_room["word_pool"]), 3)


if __name__ == "__main__":
    unittest.main()
