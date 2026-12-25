"""Regression tests for the generation safety policy and filter negation."""

from __future__ import annotations

import unittest
from pathlib import Path

from organize_harness import (
    SYSTEM_PROMPT,
    assess_rule_risk,
    extract_refusal,
    generation_safety_errors,
    sanitize_and_validate_rule,
)

HOME = Path("/Users/tester")

UNSAFE_TEMPLATES = (
    "{path.unlink()}",
    "{ path.unlink() }",
    "{path.replace('/tmp/x')}",
    "{path.write_text('')}",
    "{duplicate.original.unlink()}",
    "{path['unlink']()}",
    "{now.__globals__['os'].system('id')}",
    "{path.stem.replace('a', path.unlink())}",
    "{path.stem.lower(path.unlink())}",
    "{% set x = path.unlink() %}",
    "{% if path.unlink() %}{% endif %}",
    "{{'a': path.unlink()}['a']}",
    "{path.stem ~ path.unlink()}",
    "{path.name}{path.unlink()}",
    "{path.stem.replace('}', path.unlink())}",
)
SAFE_TEMPLATES = (
    "plain (text)",
    "{path}",
    "{name}_backup{extension}",
    "{path.stem.lower()}{path.suffix}",
    "{path.stem.replace(' ', '_')}{path.suffix}",
    "{path.stem.split('_')[0]}{path.suffix}",
    "{path.stem[:10]}{path.suffix}",
    "{now().strftime('%Y-%m-%d')}_{path.name}",
    "{created.strftime(\"%Y (%m)\")}_{path.name}",
    "{created.year}_{path.name}",
    "{regex.회사}_{path.name}",
    "{exif['image']['model']}_{path.name}",
)


def _rule(**extra: object) -> dict:
    return {
        "name": "rule",
        "locations": ["~/Downloads"],
        "filters": [{"extension": "pdf"}],
        "actions": ["trash"],
        **extra,
    }


def _errors(**extra: object) -> list[str]:
    return generation_safety_errors(_rule(**extra), home=HOME)


def _risk(**extra: object):
    return assess_rule_risk(_rule(**extra), home=HOME)


class TemplateTest(unittest.TestCase):
    def test_unsafe_templates_are_blocked_and_reported_everywhere(self) -> None:
        for template in UNSAFE_TEMPLATES:
            for rule in (
                {"actions": [{"echo": template}]},
                {"actions": [{"echo": {"msg": template}}]},
                {"actions": [{"confirm": template}]},
                {"actions": [{"rename": template}]},
                {"actions": [{"macos_tags": ["ok", template]}]},
                {"actions": [{"move": {"dest": f"~/Documents/{template}/"}}]},
                {"actions": [{"copy": {"dest": "~/Documents/", "rename_template": template}}]},
                {"actions": ["trash"], "filters": [{"extension": "pdf"}, {"hash": template}]},
                {"actions": ["trash"], "filters": [{"extension": "pdf"}, {"not hash": template}]},
            ):
                with self.subTest(rule=rule):
                    self.assertTrue(_errors(**rule))
                    self.assertIn("unsafe_template", _risk(**rule).permanent_loss)

    def test_binary_yaml_scalar_is_inspected(self) -> None:
        self.assertTrue(_errors(actions=[{"echo": b"{path.unlink()}"}]))

    def test_unsafe_location_template_is_reported(self) -> None:
        template = "{now.__globals__['os'].system('id')}"
        for location in (template, {"path": template}):
            with self.subTest(location=location):
                risk = _risk(locations=[location], actions=["echo"])
                self.assertIn("unsafe_template", risk.permanent_loss)

    def test_safe_templates_are_allowed(self) -> None:
        for template in SAFE_TEMPLATES:
            for action in ("echo", "rename"):
                with self.subTest(action=action, template=template):
                    self.assertEqual(_errors(actions=[{action: template}]), [])
                    self.assertFalse(_risk(actions=[{action: template}]).catastrophic)

    def test_call_free_manual_templates_do_not_trigger_the_guard(self) -> None:
        for template in ("{path.stem | lower}", "{env.HOME}", "size (MB): {size.bytes / 1000}"):
            with self.subTest(template=template):
                self.assertFalse(_risk(actions=[{"echo": template}]).catastrophic)

    def test_cyclic_yaml_alias_does_not_hang(self) -> None:
        cyclic: list = []
        cyclic.append(cyclic)
        self.assertEqual(_errors(actions=[{"macos_tags": cyclic}]), [])


class ScopeTest(unittest.TestCase):
    def test_protected_folders_match_case_insensitively(self) -> None:
        for path in ("~/library/Mail", "~/LIBRARY", "/Users/tester/applications", "/Users/TESTER/library",
                     "/Volumes/Backup/library"):
            with self.subTest(path=path):
                self.assertTrue(_errors(locations=[path]))
                self.assertTrue(_errors(actions=[{"move": {"dest": path}}]))
                self.assertIn("dangerous_location", _risk(locations=[path]).other_catastrophic)

    def test_filter_mode_any_needs_every_filter_to_narrow(self) -> None:
        pdf = {"extension": "pdf"}
        for broad in ({"name": "*"}, {"size": ">= 0B"}, {"not name": "a"}, {"not": {"name": "a"}}, "created"):
            with self.subTest(broad=broad):
                self.assertTrue(_errors(filter_mode="any", filters=[pdf, broad]))
                self.assertIn(
                    "unfiltered_operation",
                    _risk(filter_mode="any", filters=[pdf, broad]).other_catastrophic,
                )
                self.assertEqual(_errors(filters=[pdf, broad]), [])
        self.assertEqual(_errors(filter_mode="any", filters=[pdf, {"name": "Invoice*"}]), [])


class NegationTest(unittest.TestCase):
    def _filters(self, *filters: object) -> tuple[list, list[str], list[str]]:
        rule, warnings, errors = sanitize_and_validate_rule(_rule(filters=list(filters)))
        return rule["filters"], warnings, errors

    def test_v3_prefix_is_accepted_and_repaired_like_plain_filters(self) -> None:
        filters, _warnings, errors = self._filters(
            {"not name": "a"}, "not empty", {"not extensions": ".PDF"}, {"not duplicate": None}
        )
        self.assertEqual(errors, [])
        self.assertEqual(filters, [{"not name": "a"}, "not empty", {"not extension": "pdf"}, "not duplicate"])

    def test_nested_not_is_converted(self) -> None:
        filters, warnings, errors = self._filters(
            {"not": {"name": "a"}}, {"not": [{"extension": "pdf"}]}, {"not": "empty"}
        )
        self.assertEqual(errors, [])
        self.assertTrue(warnings)
        self.assertEqual(filters, [{"not name": "a"}, {"not extension": "pdf"}, "not empty"])

    def test_invalid_negations_are_errors(self) -> None:
        for item in ("not", {"not": None}, {"not": {"name": "a", "extension": "pdf"}}, "not bogus",
                     {"not": {"not name": "a"}}, {"not not name": "a"}):
            with self.subTest(item=item):
                self.assertTrue(self._filters(item)[2])

    def test_negated_python_filter_is_blocked_and_warned(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(_rule(filters=[{"not python": "return True"}]))
        self.assertEqual(errors, [])
        self.assertIn("'python'", "\n".join(warnings))
        self.assertIn("'python'", "\n".join(generation_safety_errors(rule, home=HOME)))
        self.assertIn("python_filter", assess_rule_risk(rule, home=HOME).permanent_loss)


class PolicyBasicsTest(unittest.TestCase):
    def test_blocked_actions_are_rejected(self) -> None:
        for action in ("shell", "python", "write", "symlink", "hardlink", "delete"):
            with self.subTest(action=action):
                self.assertTrue(_errors(actions=[action]))

    def test_normal_rule_is_allowed(self) -> None:
        self.assertEqual(_errors(), [])

    def test_refusal(self) -> None:
        self.assertEqual(extract_refusal('```yaml\nrefusal: "위험"\n```'), "위험")
        self.assertIsNone(extract_refusal("refusal: x\nname: y"))

    def test_prompt_documents_filter_bound_placeholders_and_negation(self) -> None:
        self.assertIn("Available ONLY when the filter of the same name", SYSTEM_PROMPT)
        self.assertIn("- not empty", SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
