# Deploying updates to the server

How to get a change from your computer to the live game. For the first installation,
see [HOSTING.md](HOSTING.md).

The server always installs from GitHub, never from your computer. So a deploy has two
steps: push to `main`, then run the install script on the server.

You need push access to the repository and root access to the VM. In the commands below,
replace `<vm-address>` with the VM's address on your home network (`hostname -I` on the
VM shows it) and `<name>` with the name in your public address.

## 1. Test on your computer

```
.venv/bin/python -m unittest tests.test_turns tests.test_server
.venv/bin/python -m server --host 0.0.0.0
```

The second command starts the game. Open `http://<address of this computer>:8080` on a
phone on the same Wi-Fi and play a round. Stop the server with Ctrl+C.

## 2. Push to main

```
git push origin main
```

The repository is public. Before you push, check that the change holds no passwords,
home network addresses or personal details.

## 3. Update the server

```
ssh root@<vm-address>
sh /root/install.sh
```

If root cannot log in over SSH, log in as your own user and run `su -` first.

The script fetches the latest `main`, installs what it needs, backs up the games and
restarts the server. The game is away for a few seconds, and phones reconnect by
themselves. Running games are kept. It ends with:

```
The game server is running on http://127.0.0.1:8080
```

If the server does not start, the script shows the last lines of the log instead.

The script does not update itself. If `deploy/install.sh` has changed, run this
afterwards, so that the next update uses the new one:

```
cp /opt/scorched-earth/deploy/install.sh /root/install.sh
```

## 4. Check it

On the server:

```
git -C /opt/scorched-earth log -1 --oneline     # should be your last commit
systemctl status scorched-earth --no-pager      # should say "active (running)"
journalctl -u scorched-earth -n 50 --no-pager   # should show no errors
```

Then open `https://<name>.ts.net` on a phone with Wi-Fi off and fire a shot.

## 5. Reload the phones

A phone keeps the old page until it is loaded again, so tell your friends too:

- **Home Screen icon:** close the game in the app switcher, then open it again.
- **Browser:** reload the page.

## Going back to an older version

Find the full commit number of the last good version on your computer. The short number
does not work here.

```
git log -5 --format='%H %s'
```

Then, on the server:

```
sh /root/install.sh <full commit number>
```

This keeps all games. The next `sh /root/install.sh` installs the latest `main` again,
so fix or revert the bad change there first.

### If the games are damaged too

Each update replaces the previous backup, so restore the games **before** you run the
install script again. Everything played since the last update is lost.

```
systemctl stop scorched-earth
cd /var/lib/scorched-earth
mkdir damaged
mv rooms.sqlite3* damaged/
cp -p before-update/rooms.sqlite3* .
sh /root/install.sh <full commit number>
```

Delete the `damaged` folder once everything works.

## When something is wrong

| Problem | What to do |
|---|---|
| A phone still shows the old version | Load the page again, see step 5. |
| The server has an old commit | Check that the push reached `main` on GitHub, then run the script again. |
| The server does not start | Read the log (step 4). Go back to the last good version if the cause is not clear. |
| The server runs, but the public address does not work | Run `tailscale status` and `tailscale funnel status` on the VM. If the tunnel is off, run `tailscale funnel --bg 8080`. |
| "That game is no longer available" after an update | See "Changes that affect saved games" below. |

## Changes that affect saved games

A running game is saved with all its engine data. When you add something new to the game
state, give it a default value on the class, so that older games still load. If older
games really cannot work with a change, raise `SAVE_FORMAT` in `scorch/turns.py`. Those
games can then no longer be opened, so let your friends finish them first.
