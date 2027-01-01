"""Requests for a run: an issue with the title `Run <case>`, or `System <preset> <core>: <operations>` (systems.py). Everything in an issue is the text of a stranger:
only a title that is exactly one of the known ones counts, the rest is never used."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import systems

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


def decide(title: str, user: str, number: int, earlier: list[dict], body: str = '') -> tuple[str, str]:
    """(case, '') or ('', why not). `earlier`: the accepted requests of the last 24 hours."""
    case = title if systems.read(title, body) else title.removeprefix('Run ')
    if case != title and case not in OPEN or case == title and not systems.read(title, body):
        return '', 'There is no such test. Please start it from [the page](https://hahaliu2001.github.io/nrforge-online/), which fills in the request, and do not change it.'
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
    case, why = decide(env['TITLE'], user, number, [json.loads(line) for line in lines], env.get('BODY', ''))
    if why:
        comment(repo, number, why)
        gh('issue', 'close', str(number), '--repo', repo, '--reason', 'not planned')
    else:
        gh('issue', 'edit', str(number), '--repo', repo, '--add-label', LABEL)
        comment(repo, number, f"**{case}** is starting on a machine of its own. The result will appear here and on the page. "
                              f"[Progress]({env['RUN_URL']})")
    with open(env['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"case={case}\nchanges={'Changes: ' + json.dumps(systems.changes(env.get('BODY', ''))) if case.startswith('System ') else ''}\n")


def in_english(texts: list[str]) -> list[str]:
    """As the Lab translates them; unchanged without the Lab."""
    translate = 'import json, sys; from nrlab.language import in_english; print(json.dumps([in_english(t) for t in json.load(sys.stdin)]))'
    lab = Path.home() / 'lab'
    done = lab.is_dir() and subprocess.run(['/usr/bin/python3', '-c', translate], cwd=lab, input=json.dumps(texts), capture_output=True, text=True)
    return json.loads(done.stdout) if done and done.returncode == 0 else texts


def blocks(checks: list[dict]) -> str:
    """The checks in English, and as they are if that is different: the page reads these and translates them itself."""
    def block(title: str, texts: list[str]) -> str:
        lines = [re.sub(r'/(home|tmp)/\S+', '<path>', f"{c['status']}  {' '.join(text.split())}"[:300]).replace('```', "'''") for c, text in zip(checks, texts)]
        return f'<details><summary>{title}</summary>\n\n```\n' + '\n'.join(lines) + '\n```\n\n</details>\n'
    checks = checks[:150]
    own = [c['text'] for c in checks]
    english = in_english(own)
    return block('All checks', english) + (block('中文', own) if english != own else '')


def summary(run: dict) -> str:
    """The result of a run for everyone: the verdict, the time and the checks."""
    checks, combo = run.get('checks', []), run['combo']
    others = ''.join(f', {name}' for name in run.get('thirdparty', []))
    passed = sum(c['status'] == 'PASS' for c in checks)
    return (f"## {run['case']}: {run['state']}\n\n{passed} of {sum(c["status"] != "INFO" for c in checks)} checks passed, {run.get('seconds', '?')} s, "
            f"NRForge {combo['name']} (RAN {combo['ran']}, PHY {combo['phy']}, 5GC {combo['fivegc']}){others}.\n\n{blocks(checks)}")


def report() -> None:
    env = os.environ
    repo, number, result = env['GITHUB_REPOSITORY'], int(env['NUMBER']), env.get('RESULT', '')
    state = env.get('STATE', '')
    if result and state == 'REFUSED':
        comment(repo, number, result)
    elif result and state in ('PASS', 'FAIL'):
        if capture := env.get('CAPTURE'):
            result += f'\n[Download the pcap]({capture}) (sign in to GitHub; kept for {DAYS} days)\n'
        comment(repo, number, result)
        gh('issue', 'edit', str(number), '--repo', repo, '--add-label', state)
    else:
        comment(repo, number, f"The test could not be run. This is a problem of the service, not a result of the test. [Details]({env['RUN_URL']})")
    gh('issue', 'close', str(number), '--repo', repo)


def captures(run: Path, names: list[str], to: Path, lab: Path = Path.home() / 'lab') -> None:
    """The captures of the run for everyone, without its logs. A capture that can not be read must not hide the result."""
    to.mkdir()
    for name in names:
        if (run / name).is_file():
            shutil.copy(run / name, to / name.replace('/', '-'))
    whole, clear = to / 'all.pcap', to / 'all-clear.pcap'
    if whole.is_file() and subprocess.run(['/usr/bin/python3', '-c', CLEAR, run, whole, clear], cwd=lab, capture_output=True).returncode:
        print('No capture in clear.')
        clear.unlink(missing_ok=True)


def products() -> None:
    """For the workflow: the third-party software of a case. Only an open case gets this far, also when it is started by hand."""
    case, system = os.environ['CASE'], systems.read(os.environ['CASE'], os.environ.get('CHANGES', ''))
    if not system and case not in OPEN:
        sys.exit('This is not open.')
    cases = json.loads((Path(__file__).parent.parent / 'docs/state.json').read_text())['cases']
    found = systems.load()[system[0]]['thirdparty'] if system else next(c['thirdparty'] for c in cases if c['id'] == case)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"products={' '.join(found)}\nname={system[0].replace(' ', '-') if system else case}\n")


def start() -> None:
    case, system = os.environ['CASE'], systems.read(os.environ['CASE'], os.environ.get('CHANGES', ''))
    if not system and case not in OPEN:
        sys.exit('This is not open.')
    with (Path.home() / 'run.txt').open('w') as log:  # not shown: logs are not public
        if system:
            systems.start(*system, log)
        else:
            subprocess.run(['/usr/bin/python3', './lab', 'run', case], cwd=Path.home() / 'lab', stdout=log, stderr=log)


def output(state: str, text: str) -> None:
    mark = 'end-' + os.urandom(12).hex()
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"state={state}\ntext<<{mark}\n{text}\n{mark}\n")


def result() -> None:
    """After the run: the outputs of the job."""
    if (why := Path.home() / systems.REFUSED).is_file():
        reasons = [{'status': 'FAIL', 'text': text} for text in json.loads(why.read_text())]
        output('REFUSED', f"## Not started\n\nThese values do not fit together:\n\n{blocks(reasons)}")
        return
    found = sorted(Path.home().glob('nrforge-lab/runs/*/run.json'))
    if not found:
        sys.exit('The test was not started.')
    run = json.loads(found[-1].read_text())
    if system := systems.read(os.environ['CASE'], os.environ.get('CHANGES', '')):
        run |= {'case': system[0], 'state': systems.verdict(found[-1].parent)}
    text = summary(run)
    output(run['state'], text)
    captures(found[-1].parent, run.get('pcap', []), Path.home() / 'capture')
    print(text.split('<details>')[0])


if __name__ == '__main__':
    {'accept': accept, 'products': products, 'start': start, 'result': result, 'report': report}[sys.argv[1]]()
