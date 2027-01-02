# Clean-machine test

The test suite runs in a prepared environment. This test starts from an empty one, so it
notices what the suite cannot: a wrong command in the README, a file that exists only on a
maintainer's machine, or real processes that fail together.

A major or minor release (`x.y.0`) needs it to pass. The `clean-install` job in
[`ci.yml`](../.github/workflows/ci.yml) runs it on a new hosted machine for every pull request.
[`auto-version-bump.yml`](../.github/workflows/auto-version-bump.yml) looks up that result and
does not tag the release without it.

## What it does

1. Runs the README's quick start commands exactly as written, in an empty home directory. The
   commands are read from the README, so changing one changes the test.
2. Uses the Console in a browser: wrong and right setup code, passkey, sign-in, a conversation
   with a reply, a goal, a routine, social destinations and the About page.
3. Restarts it and checks that all of that is still there.
4. Installs the newest release, creates data, upgrades to this checkout, rolls back and upgrades
   again. The same conversation must continue each time.
5. Fails on an error or traceback in the service log of the version under test, on a script error
   in the page, and when a stop takes more than 20 seconds.

A small stand-in replaces the agent CLI. The test needs no account and spends no quota, and it does
not check a real agent's answers.

## On macOS and Windows

The `desktop-install` job runs [`desktop.py`](../tests/clean_install/desktop.py) on new Linux, macOS and
Windows machines. It installs with the README's commands, lets a schedule and a private job run, stops the
Console while another schedule passes, sets up the automatic start with the commands of
[Keep schedules running](always-on.md), and checks that the missed work runs once. It does not open a
browser, sign in, restart the machine or let it sleep.

## Run it yourself

Use a machine or VM with nothing on ports 8099 and 8100. It needs git, [uv](https://docs.astral.sh/uv/),
Python 3.12+ and Node.js.

```bash
npm install --prefix /tmp/browser playwright
/tmp/browser/node_modules/.bin/playwright install --with-deps chromium
NODE_PATH=/tmp/browser/node_modules SHOTS=/tmp/shots tests/clean_install/run.sh
```

Screenshots land in `SHOTS`. When a step fails, the script names it and prints the log lines.
