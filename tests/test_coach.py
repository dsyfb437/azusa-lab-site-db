"""Exercise the Issue flow with no network or Docker dependencies."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import tutor
import grade
from infra import issue


class CoachTest(unittest.TestCase):
    def test_progress_and_hints(self):
        records = []
        comments = []

        def api(path="", data=None, method=None):
            if path.startswith("?"):
                return records
            if method=="PATCH":
                records[0].update(data)
            elif data is None:
                return comments
            else:
                entry = dict(data, user={"login": issue.BOT}, number=1,
                             html_url=f"https://example.invalid/{len(comments)}",comments=0)
                if path:
                    comments.append(entry)
                    records[0]["comments"]=len(comments)
                else:
                    records.append(entry)
                return entry

        with tempfile.TemporaryDirectory() as d, patch.object(issue,"api",api), patch.dict(os.environ):
            event=Path(d)/"event.json"
            os.environ.update(GITHUB_EVENT_PATH=str(event),GITHUB_REPOSITORY="student/blog",
                              GITHUB_EVENT_NAME="repository_dispatch")
            for stage in [0,1,2,2,4,3,4,5,4,5]:
                event.write_text(json.dumps({"client_payload":{"stage":stage}}))
                issue.main()
            self.assertEqual(len(records),1)
            self.assertEqual(len(comments),5)
            self.assertIn("codespaces/new/student/blog",records[0]["body"])
            self.assertIn("🏆 已通关",records[0]["body"])
            for comment in comments:
                self.assertEqual(records[0]["body"].count(comment["html_url"]), 1)
            for i,entry in enumerate(records+comments[:-1],1):
                body=entry["body"]
                self.assertIn(f"第 {i}/5 步",body)
                self.assertIn("<details>",body)
                self.assertIn("</details>",body)
                self.assertNotIn("./lab ",body)
                self.assertNotIn("回复 `提示`",body)
            self.assertIn("LAB01-OK",comments[-1]["body"])
            self.assertIn("19 项检查全部通过",comments[-1]["body"])

    def test_student_panels(self):
        with patch.dict(os.environ, GITHUB_REPOSITORY="learner/blog"):
            for n in range(5):
                text = issue.panel(n)
                with self.subTest(step=n + 1):
                    self.assertIn("### 📖", text)
                    self.assertIn("### ⌨️", text)
                    self.assertNotIn("{{repo}}", text)
                    self.assertNotIn("./lab ", text)
                    self.assertEqual(text.count("<details>"), text.count("</details>"))
                    self.assertEqual(text.count("<summary>"), text.count("<details>"))
                    self.assertEqual(text.count("```") % 2, 0)
                    self.assertNotIn("<details>", tutor.lesson(n))
                    self.assertNotIn("{{repo}}", tutor.lesson(n))
                    for block in re.findall(r"^```sh\n(.*?)\n```$", text, re.M | re.S):
                        subprocess.run(["bash","-n"],input=block,text=True,check=True)

    def test_do_not_restart_inside_editor(self):
        def run(machine, cmd):
            if cmd.startswith("sed "):
                return "10.52.7.20"
            if cmd == "pgrep -x nano":
                return "82"
            self.fail(f"Should have deferred restart, got {cmd}")

        with patch.object(tutor, "run", run):
            self.assertFalse(tutor.apply_bind_address())

    def test_web_requires_two_sites_and_preview_alias(self):
        with patch.object(grade, "run", return_value=""), patch.object(grade, "firewall"), \
                patch.object(grade, "get_page") as http:
            for default, preview, expected in (
                (b"default", b"blog", True),
                (b"blog", b"blog", False),
                (b"default", b"default", False),
            ):
                http.side_effect = [(200, b"blog"), (200, default), (200, preview)]
                self.assertEqual(list(grade.web())[-1][0], expected)

    def test_retry_and_monotonicity(self):
        with tempfile.TemporaryDirectory() as d, patch.object(tutor,"STATE",Path(d)/"progress"), \
                patch.object(tutor,"run",return_value=""), patch.object(tutor,"apply_bind_address",return_value=False), \
                patch.object(tutor,"notify",side_effect=[False,True,True]) as post:
            current=4
            def step(i,size):
                return (str(i),lambda: [(i<current,"check")]*size)
            with patch.object(tutor,"STEPS",[step(i,n) for i,n in enumerate(tutor.SIZES)]):
                self.assertFalse(tutor.tick())
                self.assertFalse(tutor.tick())
                current=3
                self.assertFalse(tutor.tick())
                self.assertEqual(tutor.stored(),4)
                current=5
                self.assertTrue(tutor.tick())
            self.assertEqual([c.args[0] for c in post.call_args_list],[4,4,5])
