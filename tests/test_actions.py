import json
import threading
import unittest

from bladesky.actions import ActionPlanError, execute_if_approved, parse_action_plan


class ActionParsingTests(unittest.TestCase):
    def parse(self, actions):
        return parse_action_plan(
            json.dumps({"actions": actions}), width=800, height=600
        )

    def test_accepts_supported_actions_with_valid_fields(self):
        actions = [
            {"action": "click", "x": 799, "y": 599},
            {"action": "type_text", "text": "hello"},
            {"action": "hotkey", "keys": ["ctrl", "a"]},
            {"action": "scroll", "x": 10, "y": 20, "amount": -120},
            {"action": "wait", "seconds": 0.25},
            {"action": "done", "message": "Finished"},
        ]
        result = self.parse(actions)
        self.assertEqual(len(result), 6)
        self.assertEqual(result[2]["keys"], ["ctrl", "a"])

    def test_rejects_out_of_bounds_coordinates_and_extra_fields(self):
        with self.assertRaises(ActionPlanError):
            self.parse([{"action": "click", "x": 800, "y": 10}])
        with self.assertRaises(ActionPlanError):
            self.parse([{"action": "click", "x": 10, "y": 10, "button": "right"}])

    def test_rejects_invalid_keys_oversized_wait_and_nonfinal_done(self):
        with self.assertRaises(ActionPlanError):
            self.parse([{"action": "key_press", "key": "launch-malware"}])
        with self.assertRaises(ActionPlanError):
            self.parse([{"action": "wait", "seconds": 11}])
        with self.assertRaises(ActionPlanError):
            self.parse(
                [
                    {"action": "done", "message": "Finished"},
                    {"action": "click", "x": 1, "y": 1},
                ]
            )

    def test_rejects_duplicate_json_keys(self):
        with self.assertRaises(ActionPlanError):
            parse_action_plan(
                '{"actions":[{"action":"click","x":1,"x":2,"y":3}]}', 800, 600
            )


class ApprovalGateTests(unittest.TestCase):
    def test_unapproved_or_stopped_actions_are_never_executed(self):
        calls = []
        stop = threading.Event()
        executor = lambda action, event: calls.append(action)
        action = {"action": "click", "x": 1, "y": 2}
        self.assertFalse(execute_if_approved(action, False, executor, stop))
        stop.set()
        self.assertFalse(execute_if_approved(action, True, executor, stop))
        self.assertEqual(calls, [])

    def test_approved_action_is_executed_once(self):
        calls = []
        stop = threading.Event()
        action = {"action": "wait", "seconds": 0}
        self.assertTrue(
            execute_if_approved(action, True, lambda a, e: calls.append(a), stop)
        )
        self.assertEqual(calls, [action])


if __name__ == "__main__":
    unittest.main()
