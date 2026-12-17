"""Offline dashboard test: drives app.py headlessly on a copy of the sample output."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent


class DashboardTests(unittest.TestCase):
    def test_edited_email_is_rechecked(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "output"
            shutil.copytree(ROOT / "output", out)
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
            app.sidebar.text_input[1].set_value(str(out)).run()
            self.assertIn("Grounding check passed", app.success[0].value)

            draft = app.text_area[0]
            draft.set_value(draft.value + "\nWe will refund Rs 99,999.").run()
            self.assertEqual(len(app.success), 0)
            self.assertIn("Rs 99,999", app.warning[0].value)

            next(b for b in app.button if b.label == "Save Edits to Disk").click().run()
            saved = json.loads((out / "structured_data" / "complaint_001_pdf.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["grounding_warnings"], ["Unverified amount in email: Rs 99,999"])


if __name__ == "__main__":
    unittest.main()
