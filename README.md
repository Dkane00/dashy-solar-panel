# Solar data panel for Dashy

Adds a **Solar** card to a Dashy dashboard: a live sun photo, solar numbers, HF and VHF band conditions, and a 24-hour graph with the MUF going up and an estimated LUF going down.

![The Solar card: a red photo of the sun, solar numbers, HF and VHF band conditions, and a 24-hour graph of MUF and LUF](docs/solar-card.png)

*An example from December 28, 2026, on a dark custom theme. The card takes its colors from your own Dashy theme, so yours may look a little different.*

## What you need

- A Linux computer where **Dashy already runs in Docker**. The script does not install Dashy or Docker.
- A normal user who can use Docker (not `sudo`).
- Internet access from that computer.

Python 3, cron and flock are also needed. If one is missing, the script offers to install it with `apt`, which asks for your password.

## Install or update

On the computer that runs Dashy:

```bash
git clone https://github.com/Dkane00/dashy-solar-panel.git
cd dashy-solar-panel
./install.sh
```

To update later, run `git pull` in that folder, then `./install.sh` again. Without git, use **Code > Download ZIP** on GitHub and unpack the whole folder.

It shows what it will do and asks before changing anything. Running it again is safe: it only replaces files that changed. If more than one Dashy is running, name one:

```bash
./install.sh --container Dashy
```

## What it does

1. Checks the needed programs.
2. Copies the hourly script to `~/dashy-solar`, and the panel to a `solar` folder beside Dashy's settings.
3. If Dashy can't see that folder yet, adds one volume line to its compose file and restarts Dashy.
4. Downloads the first data, unless there is some less than an hour old.
5. Adds the Solar card to the end of the page. Dashy itself checks the edited settings first, and nothing else in them may change.
6. Adds one line to your own crontab: 7 minutes past each hour.
7. Checks that Dashy serves the panel.

Copies of the files from before are kept in `backups` inside the script folder. Dashy's settings can hold private keys, so only you can read that folder.

You can move the card in Dashy's settings file. Keep the two `solar panel` marker lines around it so `--uninstall` can find it.

## Remove

```bash
./install.sh --uninstall
```

## Good to know

- **Where the data comes from**: N0NBH (hamqsl.com, who asks for at most one download an hour), NASA SDO, Millstone Hill's ionosonde through prop.kc2g.com, and NOAA's D-RAP map.
- **24-hour rule**: every run overwrites the data. Anything that can't be replaced for 24 hours is deleted.
- **The MUF side starts nearly empty** and fills in over a day, because the source gives only the latest reading.
- **The LUF is an estimate** for 100-watt SSB voice on a 1,900-mile path, not a measurement.
- **Location**: MUF and LUF are for the eastern US. To change that, edit `MUF_STATION` in `files/fetch_solar.py` and `LAT`, `LON` in `files/luf.py`. `AT`, `P_EXP` and `GYRO` in `luf.py` also belong to that latitude.
- **Tested** with Dashy 4.7.0 and 4.10.10 on an Ubuntu server. Installing missing programs with `apt` has not been tested.
- **Problems?** Errors go to `fetch.log` in the script folder. Empty means all is well.

## Files

| File | Job |
|---|---|
| `install.sh` | The installer |
| `setup_helper.py` | Makes and checks the edits to Dashy's settings and compose file |
| `files/fetch_solar.py`, `files/luf.py` | The hourly download and the LUF estimate |
| `files/card.js`, `files/card.css` | The panel, which follows the colors of any Dashy theme |

## License

Copyright (c) 2026 David Kane W6MZT. Written with help from Claude (Anthropic).

Licensed under the MIT License; see [LICENSE](LICENSE). That covers this code. The solar data and photos belong to the sources named above and are not part of this project.
