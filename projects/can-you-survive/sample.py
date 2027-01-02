"""Voice the lines in sample.txt with the same fixed speaker embedding and settings as narrate.py."""
import pathlib, narrate
narrate.script = lambda: [("sample", s.strip()) for s in (pathlib.Path(__file__).parent / "sample.txt").read_text().splitlines() if s.strip()]
import shutil
narrate.gen(0, 1)
shutil.copytree("audio", "parts", dirs_exist_ok=True)
narrate.join()
