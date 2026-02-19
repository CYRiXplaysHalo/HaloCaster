# Halo 2 Caster

This repo contains the code to launch XEMU as a neutral host, track stats and save those to excel spreadsheets, and generate realtime caster overlays to enhance your Halo 2 LAN stream.

## Credit/History

Kantanomo originally built out this launcher, called [WhatTheFuck](https://github.com/Kantanomo/xemuh2stats/), which had the primary goal of saving the full postgame carnage repor to a spreadsheet, so people could more easily track stats at LANs. Kantanomo ran into a bit of a road block with getting the app to not crash so much due to it reading Xemu's memory suboptimally. SwiftKill was interested in using it for the [LVL50](https://www.lvl50.gg/) LAN in 2024, but it needed to be more stable as you wouldn't want a match with tens of thousands of dollars on the line crashing due to the stat tracker. Now, having working on something extremely similar for Halo: CE with Mintograde and having the same interests at SwiftKill, he introduced me to Kantanomo. From there were worked together to integrate some of Mintograde's code to help make the WhatTheFuck launcher more stable. Fortunately we were able to get it stable enough that was used to track every game at the [LVL50](https://www.lvl50.gg/) LAN. Additionally, I worked on adding stream overlays that interfaced with the launcher via a websocket server. The websocket communication makes for realtime updates and is more stable than writing to flat files. 

## Functions
- [x] Launch XEMU and read its memory in realtime
- [x] Save stats to flat file (excel spreadsheet)
- [x] Generate caster overlays that are better than Halo Infinite's

## Caster Feature
- [x] Show every player's kills, assists, and deaths
- [x] Show every player's currently held weapon
- [x] Show every player's in-game emblem
- [x] Pop-up count down weapon and power-up timers
- [x] Print in-game events
      
## TODO
- [ ] Format game event text to look better. Instead of PlayerA Killed PlayerB with Weapon, use weapon image to simplify the statement. Also change clock formatting from [M:SS:MS] to M:SS
- [ ] Flesh out mini map. Currently dots are all blue with no identification. Remedy those things by probably numbering players and numbering them on scoreboard. Add direction arrows/vectors. Need to dynamically scale plot by map. Add map background images?

## Videos

[![General Caster Demonstration](https://img.youtube.com/vi/U2vNvZ0nDzA/0.jpg)](https://youtu.be/U2vNvZ0nDzA)

[![Pop-up Countdown Timers Demonstration](https://img.youtube.com/vi/f_MKnoEy9tE/0.jpg)](https://youtu.be/f_MKnoEy9tE)

## Instructions To Use Caster Overlay

![The caster overlay when viewed in a web browser.](images/image6.png)

The scoreboard overlay displays each player's kills, assists, and deaths, as well as what weapon they are actively using, whether they are alive or dead, and what emblem they have.

This very simply is a web page that currently is set up to run on the same computer as the dedicated server, so when you launch [XEMU](https://xemu.app/) via the WhatTheFuck lanycher the websocket ip address is bound to 127.0.0.1 (the localhost, which is yourself), and to port 3333 (we just had to pick one, it can be any port that works for you). 

![Where you can modify the IP address and port number on the launcher side.](images/image11.png)

If you want to set a different IP or port, which you would only want to do if you wanted to run the scoreboard or any other overlay on a different computer than the dedi computer, you need to edit [websocket_overlays/config.js](websocket_overlays/config.js) to match what you set in the app launch window.

![Where you can modify the IP address and port number on the overlay side.](images/image4.png)

Now launch the game and for easiest testing I just do a two player splitscreen game. Once I have that running I just open [websocket_overlays/obs_overlay_v4_emblem.html](websocket_overlays/obs_overlay_v4_emblem.html) in a browser on my computer to verify it is running as expected.

![What it looks like to run a test game.](images/image2.png)

Above is me just running the test game, and below is me verifying [websocket_overlays/obs_overlay_v4_emblem.html](websocket_overlays/obs_overlay_v4_emblem.html) works in firefox.

![What it looks like when the caster overlay page is working correctly.](images/image15.png)

Now we can add this into our OBS scene. To do this, add a new source that is the Browser type. In the browser type, take the url in firefox and copy that into the URL field. This is what worked for me, but you can also try just referencing the local file directly but no guarantees that works the same way. 

The other thing I did is double the width and height of this source to better scale the scoreboard with respect to the stream. For my 1920x1080 canvas, I went with a 3840x2160 Browser source that is then scaled down to fit the canvas. Here are my settings.

![How I set up the browser source in OBS.](images/image7.png)

As you can see the default custom CSS gets rid of the background and allows the scoreboard background colors to be a little transparent too. Note I also make sure to refresh the browser when the scene becomes active. If the scoreboard seems to no longer update, just hide and bring back this browser source to refresh the page and it should be good to go. And here we go we have a working scoreboard overlay.

![How OBS looks when you've configured everything correctly.](images/image3.png)

If you want to manipulate the scoreboard the easiest method is probably to manipulate the source. You can crop it around each scoreboard, make a duplicate so you have both, and move them around as you desire if you want. You can also edit the HTML or CSS in the file itself but the deeper you go into that, the more likely some issues will arise. Javascript interfaces with the websocket layer and if there’s no div to put the text and images then those will just stop working.

### Instructions to use weapon timers:

Another cool feature we have is an overlay that pops up whenever a power weapon is going to respawn. This feature I would still like to fine tune some but is very useful from viewers and casters, knowing whether or not players are correctly making a push for a power weapon. Similar to the scoreboard, you just simply have to add a source for the file [websocket_overlays/obs_overlay_netgame_v2.html](websocket_overlays/obs_overlay_netgame_v2.html).

The main differences with this one though is you do not need to overscale it like you do with the scoreboard, and you have to add a filter to chroma key out the background (basically applying a green screen). I don’t know why but the same background as the scoreboard just did not seem to work with this and that might have to do with this respawn timers only appearing when necessary. Here’s what my source looks like.

![How I set up the browser source in OBS for the powerup/power weapon timers.](images/image10.png)

And here’s how that chroma key filter is set up:

![How I set up the chrom key filter, which eliminates the background.](images/image5.png)

And that’s it. To test it you can pick up a power weapon and throw it off the map. Be patient, but about like a minute later you should see a timer appear in the bottom left corner. When there are multiple power weapons on respawn they will all appear in order down there. 

### Instructions to use game event logs:

The latest thing we have, Kant built out but I haven’t fully designed is the game events. Not terribly important as the in-game HUD features nearly the same info but it can allow you to put this anywhere on screen and make it more legible and not team biased. The page for this is [websocket_overlays/obs_overlay_game_events.html](websocket_overlays/obs_overlay_game_events.html).

![Example output of game events.](images/image13.png)

The browser source I set to a resolution of 800x300, that seemed to more or less crop the page to where the text would be. You can play around with this but this source is not one you would just have stretch to fit over the whole canvas and instead should just be in one pocket. 

![How I set up the browser source in OBS for game events.](images/image8.png)

![Example of it working correctly.](images/image12.png)

### Instructions to use minimap:

Now this is the least developed overlay, but maybe the coolest. Basically you can get the player’s represented as dots and have that update in realtime, but currently there is no “map” for that to be displayed over. So I don’t expect this to get used yet but figured I would share. The page for this is [websocket_overlays/minimap.html](websocket_overlays/minimap.html).

This page requires entering in the ip and port and pressing connect first, so it might make more sense to leave this open in a browser, and then add this a a window source and not a browser source.

![The debug minimap webpage. Very WIP.](images/image9.png)

Those notes are for me to add to it. But yeah you can add the window source and crop it to something like this:

![How I've set it up in OBS for testing.](images/image1.png)

And here’s the source settings:

![How the source is configured.](images/image14.png)

But like I said this one is the most WIP and I don't expect it to be used on a stream. If you want to test it out and give me feedback though I would certainly welcome it. The dots represent the player colors and they get bigger and smaller depending upon how high or low they are in the map, relatively speaking.

## Dedicated Server (Linux)

HaloCasterLinux is the headless Linux port that runs on a Proxmox LXC container (CT 122, hostname `dediiiii`). It provides a web dashboard for launching xemu, hooking into game memory via QMP, and serving live stats.

### Deploying Changes

To pull updated files from a branch to the dedi (CT 122):
```bash
cd /root/HaloCaster && git fetch origin <branch-name> && git checkout origin/<branch-name> -- <file-path> && systemctl restart halocaster
```

### Architecture

- Deployed at `/root/HaloCaster/HaloCasterLinux/` on CT 122
- Entry point: `run.py --port 5000` (Flask web dashboard + QMP engine)
- Core modules in `halocaster/` package: `engine.py`, `web.py`, `memory.py`, `qmp.py`, `offsets.py`, `stats.py`, `player_tracker.py`, `sftp.py`, `export.py`, `config.py`
- xemu launched via the `/api/launch` endpoint on the dashboard, connects via QMP on port 4444
- xemu requires a virtual framebuffer (Xvfb on display `:99`) provided by `xvfb-vnc.service`

### Systemd Services

**halocaster.service** - Main application
```ini
[Unit]
Description=HaloCaster Web Dashboard
After=network.target xvfb-vnc.service
Requires=xvfb-vnc.service

[Service]
WorkingDirectory=/root/HaloCaster/HaloCasterLinux
ExecStart=/usr/bin/python3 run.py --port 5000
Environment=DISPLAY=:99
Environment=SDL_AUDIODRIVER=dummy
Environment=QEMU_AUDIO_DRV=none
Restart=on-failure
```

**xvfb-vnc.service** - Virtual framebuffer + VNC (websockify on port 6080)

### Network (Proxmox)

CT 122 sits on a private bridge and requires NAT port forwarding from the Proxmox host:

- CT 122 IP: `10.10.10.3/24` on bridge `vmbr1`, gateway `10.10.10.1`
- Public IP: `66.85.74.142` (on the Proxmox host, `vmbr0`)
- `firewall=1` is enabled in the CT's Proxmox config

**Required iptables rules on the Proxmox host:**
```bash
# Forward port 5000 to CT 122
iptables -t nat -A PREROUTING -i vmbr0 -p tcp --dport 5000 -j DNAT --to 10.10.10.3:5000
iptables -A FORWARD -p tcp -d 10.10.10.3 --dport 5000 -j ACCEPT

# Persist rules (iptables-persistent is installed)
iptables-save > /etc/iptables/rules.v4
```

### Ports

| Port | Service | Location |
|------|---------|----------|
| 5000 | HaloCaster web dashboard | CT 122 |
| 4444 | xemu QMP | CT 122 (localhost) |
| 6080 | websockify / VNC | CT 122 |
| 22   | SSH | CT 122 |
| 8085 | VPS webhook server (`halocaster_server_fixed.py`) | Separate or same host |

### Troubleshooting

- **Dashboard doesn't load externally**: Check iptables NAT rules on the Proxmox host. Watch for stale rules pointing to a wrong CT IP (e.g. `10.10.10.2` instead of `.3`). Use `iptables -t nat -L PREROUTING -n -v | grep 5000` to inspect.
- **xemu fails with "x11 not available"**: Xvfb isn't running. Check `systemctl status xvfb-vnc` inside the CT.
- **xemu shows as `<defunct>`**: Zombie process. `kill -9 <pid>` and relaunch from the dashboard.
- **Check service status**: `systemctl status halocaster` inside the CT.
- **No journal logs**: CT may not have persistent journald. Use `systemctl status` output directly.
