"""Replace the generated result macros in a .tex file with their literal values.

    cd backend
    .venv/Scripts/python -m ai.eval.expand_macros IN.tex OUT.tex

Produces a standalone file (no \\input{results}) for authors who edit by hand.
"""
import re
import sys
from pathlib import Path

RESULTS = Path(__file__).parents[3] / "docs" / "paper-medone" / "results.tex"


def main(src: str, dst: str):
    values = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", RESULTS.read_text(encoding="utf-8")))
    text = Path(src).read_text(encoding="utf-8")
    missing = set()

    def sub(m):
        name = m.group(1)
        if name in values:
            return values[name]
        if name[0].isupper() and name not in KNOWN_LATEX:
            missing.add(name)
        return m.group(0)

    # \Name{} or \Name followed by a non-letter; longest names first via the regex itself.
    text = re.sub(r"\\([A-Za-z]+)(?:\{\})?", sub, text)
    if missing:
        sys.exit(f"undefined macros: {sorted(missing)}")
    Path(dst).write_text(text, encoding="utf-8")
    print(f"wrote {dst}")


KNOWN_LATEX = {"BibTeX", "IEEEoverridecommandlockouts", "IEEEauthorblockN", "IEEEauthorblockA",
               "IEEEkeywords", "IEEEPARstart", "IF", "ENDIF", "ELSE", "REQUIRE", "ENSURE", "RETURN", "STATE",
               "FOR", "ENDFOR"}

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
