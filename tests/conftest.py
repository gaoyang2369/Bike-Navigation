from pathlib import Path

# Native Windows TEMP can point at an inaccessible account directory.
Path(__file__).resolve().parents[1].joinpath('.tmp').mkdir(exist_ok=True)
