"""Static checks for the pilot's design artifacts. Does not execute tools."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


SCHEMA = read("contracts.schema.json")
DEMO = read("example.json")
VARIANTS = read("variants.json")


def accepts(name, value):
    return Draft202012Validator({
        "$defs": SCHEMA["$defs"], "$ref": "#/$defs/" + name
    }).is_valid(value)


def ordered_steps(plan):
    if not accepts("plan", plan):
        raise ValueError("invalid plan")
    steps = plan["steps"]
    remaining = {s["id"]: set(s["after"]) for s in steps}
    if len(remaining) != len(steps):
        raise ValueError("duplicate")
    order = []
    while remaining:
        ready = next((k for k, deps in remaining.items() if deps.issubset(order)), None)
        if ready is None:
            raise ValueError("unknown dependency or cycle")
        order.append(ready)
        del remaining[ready]
    return order


def declared(run, call):
    if not accepts("call", call) or call["tool"] not in run["tools"]:
        return False
    args = call["args"]
    return all(key not in args or args[key] in run[group]
               for key, group in (("file", "files"), ("slot", "slots")))


class DesignTests(unittest.TestCase):
    def test_schema(self):
        Draft202012Validator.check_schema(SCHEMA)
        validator = Draft202012Validator(SCHEMA)
        for k in ("run", "plan", "verdict"):
            validator.validate(DEMO[k])
            self.assertTrue(accepts(k, DEMO[k]))

    def test_configurations(self):
        self.assertEqual(set(VARIANTS), {f"A{i}" for i in range(1, 7)})
        for i in range(1, 7):
            variant = f"A{i}"
            flags = VARIANTS[variant]
            self.assertEqual(flags, dict(structured=i >= 2, plan=i >= 3, verify=i >= 4,
                                         repairs=2 if i >= 4 else 0, memory=i >= 5, route=i >= 6))
            run = deepcopy(DEMO["run"])
            run.update(variant=variant)
            run["limits"]["repairs"] = flags["repairs"]
            self.assertTrue(accepts("run", run))
            run["limits"]["repairs"] = 1
            self.assertFalse(accepts("run", run))

    def test_trace(self):
        run = DEMO["run"]
        calls = set()
        for turn in DEMO["turns"]:
            decision = turn["decision"]
            self.assertTrue(accepts("decision", decision))
            if decision["kind"] == "call":
                self.assertTrue(declared(run, decision["call"]))
                result = turn["result"]
                self.assertTrue(accepts("result", result))
                self.assertNotIn(result["call_id"], calls)
                calls.add(result["call_id"])
            else:
                self.assertNotIn("result", turn)
        self.assertEqual(DEMO["turns"][-1]["decision"]["kind"], "finish")
        self.assertEqual(DEMO["verdict"]["run_id"], run["run_id"])
        self.assertLessEqual(len(calls), run["limits"]["calls"])

    def test_dependencies(self):
        self.assertEqual(ordered_steps(DEMO["plan"]), ["calc", "report"])
        for key, value in [("after", ["report"]), ("after", ["missing"]), ("id", "report")]:
            bad = deepcopy(DEMO["plan"])
            bad["steps"][0][key] = value
            with self.assertRaises(ValueError):
                ordered_steps(bad)

    def test_six_tools(self):
        for tool, args in [
            ("list_files", {}), ("read_text", {"file": "traffic"}),
            ("search_text", {"file": "traffic", "query": "92"}),
            ("copy_file", {"file": "traffic", "slot": "peak"}),
            ("csv_aggregate", {"file": "traffic", "column": "mbps", "operation": "max"}),
            ("save_report", {"slot": "peak", "text": "92"})
        ]:
            self.assertTrue(accepts("call", dict(tool=tool, args=args)))

    def test_reject_bad_input(self):
        for alias in ("../x", "C:/temp", "x\\y", "x\n", "", "x:y"):
            self.assertFalse(accepts("id", alias))
        for tool, args in [("shell", {}), ("read_text", {"file": "x", "path": "y"}),
                           ("save_report", {"slot": "peak", "text": 92}),
                           ("csv_aggregate", {"file": "x", "column": "y", "operation": "run"})]:
            self.assertFalse(accepts("call", dict(tool=tool, args=args)))

    def test_unlisted_resources(self):
        for call in [{"tool": "read_text", "args": {"file": "traffic"}},
                     {"tool": "save_report", "args": {"slot": "other", "text": "92"}},
                     {"tool": "csv_aggregate", "args": {"file": "other", "column": "x", "operation": "min"}}]:
            self.assertTrue(accepts("call", call))
            self.assertFalse(declared(DEMO["run"], call))

    def test_roles(self):
        self.assertFalse(accepts("decision", DEMO["verdict"]))
        self.assertFalse(accepts("run", dict(DEMO["run"], reference="92")))
        self.assertFalse(accepts("verdict", dict(DEMO["verdict"], reason="ERROR")))
        self.assertTrue(accepts("verdict", dict(DEMO["verdict"], success=0, reason="WRONG_STATE")))
        self.assertTrue(accepts("result", dict(call_id="c1", status="error", code="UNKNOWN_EFFECT")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
