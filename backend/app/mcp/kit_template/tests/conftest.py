import sys
from pathlib import Path

# make `import wati_kit` work however pytest is launched from inside the kit
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
