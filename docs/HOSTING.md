# Hosting on Proxmox with a free tunnel

Friends reach the game through Tailscale Funnel. It gives the server a public
`https://….ts.net` address, so you open no router ports and need no domain. Only this
server needs Tailscale; your friends just open the link.

## 1. Make a VM

Create a Debian 12 or newer VM in Proxmox: 1 CPU core, 1 GB memory, 8 GB disk. During
the Debian installation choose only "SSH server" and "standard system utilities".

Name it something neutral, such as `game`. The name becomes part of the public address.

## 2. Install the game

In the VM, as root:

```
apt-get install -y curl
curl -fsSLO https://raw.githubusercontent.com/adeb00/scorched-earth/main/deploy/install.sh
sh install.sh
```

The game runs as its own user without admin rights. It can only talk to programs on the
VM itself, so it cannot reach your home network.

## 3. Open the tunnel

Install Tailscale by following <https://tailscale.com/download/linux>, then:

```
tailscale up
tailscale funnel --bg 8080
```

Both commands may show a link to approve in your browser. The second one prints the
public address. It can take 10 minutes before that address works everywhere.

The setting survives a restart of the VM. `tailscale funnel reset` closes the tunnel.
In the Tailscale admin console, turn off key expiry for this machine. Otherwise it is
logged out after a while.

## See all games

The page `/admin` lists every game on the server: who plays, who is online, whose turn it
is and when it last changed. It is off until you set a password. As root on the VM:

```
(umask 077; echo "ADMIN_PASSWORD=$(openssl rand -hex 16)" > /etc/scorched-earth.env)
systemctl restart scorched-earth
cat /etc/scorched-earth.env
```

Then open `https://….ts.net/admin` and log in with that password. The page
is on the public address, so use a long random password like this one. After 10 wrong
passwords in a minute, nobody can see the list for up to a minute.

To turn the page off, delete the file and restart the server.

## Looking after it

| Task | How |
|---|---|
| Update the game | `sh install.sh` again. Running games are kept. See [DEPLOYING.md](DEPLOYING.md). |
| Undo a bad update | See [Going back to an older version](DEPLOYING.md#going-back-to-an-older-version). |
| Read the log | `journalctl -u scorched-earth -n 50` |
| Backups | Schedule a VM backup in Proxmox under Datacenter > Backup. |

## Who can get in

Anyone who finds the address can open the page and make a game. To get into *your* game
they need its code. Wrong codes are limited to 30 a minute for all visitors together,
and new games to 30 an hour. A game cannot be joined once it has started.
