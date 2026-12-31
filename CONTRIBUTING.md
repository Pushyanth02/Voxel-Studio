# Contributing

Use a branch from main. Describe what changes for a director or an agent, add a regression test, and include the smallest reproducible example. Refer to the [guide](GUIDE.md) for command contracts and the [architecture](docs/ARCHITECTURE.md) for module boundaries.

## Local checks

Use Python 3.10+, g++ with C++20 and FFmpeg with ffprobe, AAC, mov_text and libx264. Run from the repository root in a virtual environment.

```sh
python -m pip install -r legacy/requirements.txt
python v1.py doctor
python -m unittest discover -s tests -v
(cd legacy && python -m unittest discover -s tests -v)
python -S maintenance/check_release.py
```

Two legacy integrations use optional external Part 2 projects and vengi. Report skips along with failures. Inspect a rendered shot for visible changes and document the tested aspect and frame range. A passing automated check leaves creative approval to a human.

Keep the pinned legacy distribution unchanged unless the contribution explicitly updates that baseline. Add runtime modules to maintenance/runtime-files.txt. Never include project stores, private recordings, credentials, compiled workers or approvals in a patch. Include origin and permission information for new assets. See [release operations](docs/RELEASING.md).
