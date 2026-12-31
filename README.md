# nrforge-online

Run tests of NRForge, a complete 5G standalone system in software, and read the results: **https://hahaliu2001.github.io/nrforge-online/**

A request is an issue with the title `Run <case>`. GitHub Actions runs the case on a new computer and posts the result as a comment; the page shows it. The programs are not public.

| File | Content |
|---|---|
| `open.txt` | The cases that everyone can run |
| `lab.txt` | The commit of the test system that the runs use |
| `docs/` | The site, written by `python3 tools/build.py LAB`; do not edit it |
| `tools/thirdparty.py` | Installs the third-party software of a case; GitHub caches what was built |
| `web/` | What the site has in place of the server of the test system |
| `tools/` | The generator, the handling of requests, and trials of cases before they are opened |

To look at the site before it is published: `python3 tools/preview.py`. Tests: `python3 tests/test_request.py`
