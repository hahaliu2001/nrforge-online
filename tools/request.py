"""Requests for a run: an issue with the title `Run <case>`. Everything in an issue is the text of a stranger:
only a title that is exactly one of the known cases counts, the rest is never used."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

OPEN = (Path(__file__).parent.parent / 'open.txt').read_text().split()  # the cases that everyone can run
PER_USER, PER_DAY = 10, 200  # runs in 24 hours
LABEL = 'run'
DAYS = 30  # that GitHub keeps a capture, as in run.yml
# In the checkout of the Lab: a second capture in clear, if the run used ciphering.
CLEAR = '''import sys
from pathlib import Path
from nrlab import decipher, server
if server.ciphered(Path(sys.argv[1])):
    decipher.decipher(Path(sys.argv[2]), Path(sys.argv[3]))
'''


def decide(title: str, user: str, number: int, earlier: list[dict]) -> tuple[str, str]:
    """(case, '') or ('', why not). `earlier`: the accepted requests of the last 24 hours."""
    case = title.removeprefix('Run ')
    if case not in OPEN or title == case:
        return '', f"There is no such test. The title must be `Run <case>`, with a case that [the page](https://hahaliu2001.github.io/nrforge-online/tests.html) can start."
    earlier = [i for i in earlier if i['number'] != number]
    mine = [i for i in earlier if i['user'] == user]
    if any(i['state'] == 'open' for i in mine):
        return '', 'Another test of yours is still running. Please wait for its result, then start this one again.'
    if len(mine) >= PER_USER:
        return '', f'You have started {PER_USER} tests in the last 24 hours, which is the limit. Please come back later.'
    if len(earlier) >= PER_DAY:
        return '', 'The limit of tests for today is reached. Please come back tomorrow.'
    return case, ''


def gh(*args: str, text: str | None = None) -> str:
    return subprocess.run(['gh', *args], input=text, capture_output=True, text=True, check=True).stdout


def comment(repo: str, number: int, text: str) -> None:
    gh('issue', 'comment', str(number), '--repo', repo, '--body-file', '-', text=text)


def accept() -> None:
    env = os.environ
    repo, number, user = env['GITHUB_REPOSITORY'], int(env['NUMBER']), env['USER_LOGIN']
    now = datetime.now(timezone.utc)
    since = f'{now - timedelta(days=1):%Y-%m-%dT%H:%M:%SZ}'
    lines = gh('api', '--paginate', f'repos/{repo}/issues?state=all&labels={LABEL}&since={since}&per_page=100', '--jq',
               f'.[] | select(.created_at > "{since}") | {{number, state, user: .user.login}} | @json').splitlines()
    case, why = decide(env['TITLE'], user, number, [json.loads(line) for line in lines])
    if why:
        comment(repo, number, why)
        gh('issue', 'close', str(number), '--repo', repo, '--reason', 'not planned')
    else:
        gh('issue', 'edit', str(number), '--repo', repo, '--add-label', LABEL)
        comment(repo, number, f"**{case}** is starting on a machine of its own. The result will appear here and on the page. "
                              f"[Progress]({env['RUN_URL']})")
    with open(env['GITHUB_OUTPUT'], 'a') as out:
        out.write(f'case={case}\n')


def summary(run: dict) -> str:
    """The result of a run for everyone: the verdict, the time and the checks."""
    checks, combo = run.get('checks', []), run['combo']
    others = ''.join(f', {name}' for name in run.get('thirdparty', []))
    passed = sum(c['status'] == 'PASS' for c in checks)
    lines = [re.sub(r'/(home|tmp)/\S+', '<path>', f"{c['status']}  {' '.join(c['text'].split())}"[:300]).replace('```', "'''") for c in checks[:150]]
    return (f"## {run['case']}: {run['state']}\n\n{passed} of {len(checks)} checks passed, {run.get('seconds', '?')} s, "
            f"NRForge {combo['name']} (RAN {combo['ran']}, PHY {combo['phy']}, 5GC {combo['fivegc']}){others}.\n\n<details><summary>All checks</summary>\n\n```\n" + '\n'.join(lines) + '\n```\n\n</details>\n')


def report() -> None:
    env = os.environ
    repo, number, result = env['GITHUB_REPOSITORY'], int(env['NUMBER']), env.get('RESULT', '')
    state = env.get('STATE', '')
    if result and state in ('PASS', 'FAIL'):
        if capture := env.get('CAPTURE'):
            result += f'\n[Download the pcap]({capture}) (sign in to GitHub; kept for {DAYS} days)\n'
        comment(repo, number, result)
        gh('issue', 'edit', str(number), '--repo', repo, '--add-label', state)
    else:
        comment(repo, number, f"The test could not be run. This is a problem of the service, not a result of the test. [Details]({env['RUN_URL']})")
    gh('issue', 'close', str(number), '--repo', repo)


def captures(run: Path, names: list[str], to: Path) -> None:
    """The captures of the run for everyone, without its logs. A capture that can not be read must not hide the result."""
    to.mkdir()
    for name in names:
        if (run / name).is_file():
            shutil.copy(run / name, to / name.replace('/', '-'))
    whole, clear = to / 'all.pcap', to / 'all-clear.pcap'
    if whole.is_file() and subprocess.run(['/usr/bin/python3', '-c', CLEAR, run, whole, clear], cwd=Path.home() / 'lab', capture_output=True).returncode:
        print('No capture in clear.')
        clear.unlink(missing_ok=True)


def products() -> None:
    """For the workflow: the third-party software of a case. Only an open case gets this far, also when it is started by hand."""
    case = os.environ['CASE']
    if case not in OPEN:
        sys.exit('This case is not in open.txt.')
    cases = json.loads((Path(__file__).parent.parent / 'docs/state.json').read_text())['cases']
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"products={' '.join(next(c['thirdparty'] for c in cases if c['id'] == case))}\n")


def result() -> None:
    """After the run: the outputs of the job."""
    found = sorted(Path.home().glob('nrforge-lab/runs/*/run.json'))
    if not found:
        sys.exit('The test was not started.')
    run = json.loads(found[-1].read_text())
    text, mark = summary(run), 'end-' + os.urandom(12).hex()
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"state={run['state']}\ntext<<{mark}\n{text}\n{mark}\n")
    captures(found[-1].parent, run.get('pcap', []), Path.home() / 'capture')
    print(text.split('<details>')[0])


if __name__ == '__main__':
    {'accept': accept, 'products': products, 'result': result, 'report': report}[sys.argv[1]]()
