"""Run the CLI from a source checkout: python main.py analyze sample.log

After `pip install .` the same commands are available as `testlog ...`.
"""

from testlog.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
