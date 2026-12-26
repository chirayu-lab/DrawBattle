import unittest
from unittest import mock

import app as server


class RoomMembershipTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(server.rooms.clear)
        self.addCleanup(server.player_rooms.clear)

    def client(self):
        client = server.socketio.test_client(server.app)

        def disconnect():
            if client.is_connected():
                client.disconnect()

        self.addCleanup(disconnect)
        return client

    def host_room(self):
        host = self.client()
        host.emit("create_room")
        code = next(event["args"][0]["code"] for event in host.get_received()
                    if event["name"] == "room_created")
        host.emit("join_room", {"code": code, "player_id": "host", "username": "Host"})
        return host, code

    def test_host_can_start_a_new_room_after_disconnecting_without_leaving(self):
        original, old_code = self.host_room()
        original.disconnect()
        host, code = self.host_room()
        guest = self.client()
        guest.emit("join_room", {"code": code, "player_id": "guest", "username": "Guest"})

        with mock.patch.object(server.socketio, "start_background_task"):
            host.emit("start_game")
        self.assertTrue(server.rooms[code]["started"])
        self.assertFalse(server.rooms[old_code]["started"])
        self.assertIn("host", server.rooms[old_code]["players"])
        self.assertNotIn("host", server.rooms[old_code]["player_sids"])

    def test_game_reconnect_and_leave_affect_only_the_current_room(self):
        original, old_code = self.host_room()
        original.disconnect()
        lobby, code = self.host_room()
        room = server.rooms[code]
        room["started"] = True
        game = self.client()
        game.emit("game_join", {"code": code, "player_id": "host"})
        lobby.emit("leave_room")
        lobby.disconnect()
        self.assertIn(code, server.rooms)
        self.assertIn("host", room["player_sids"])

        game.emit("leave_room")
        self.assertNotIn(code, server.rooms)
        self.assertIn("host", server.rooms[old_code]["players"])
