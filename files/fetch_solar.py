#!/usr/bin/env python3
"""Fetch solar data for the Dashy solar card. Runs hourly from cron.

Numbers: hamqsl.com XML feed by N0NBH, who asks for at most one update an hour.
Photos:  NASA Solar Dynamics Observatory (SDO).
MUF:     Millstone Hill ionosonde (GIRO) through prop.kc2g.com. The site gives only the
         latest reading, so each run adds one to our own 24-hour history.
LUF:     our own estimate for 100-watt SSB voice, worked out in luf.py. NOAA's D-RAP map
         raises it during solar flares.
Every run overwrites the files. Anything that fails its checks is skipped and the last good
copy stays, but never for more than 24 hours: after that it is deleted.
Usage: fetch_solar.py OUTPUT_FOLDER
"""
import json, os, sys, tempfile, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from luf import LAT, LON, luf_estimate

FEED = "https://www.hamqsl.com/solarxml.php"
PHOTO = "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_%s.jpg"
MUF = "https://prop.kc2g.com/api/stations.json"
MUF_STATION = "MHJ45"
DRAP = "https://services.swpc.noaa.gov/text/drap_global_frequencies.txt"
KEEP = timedelta(hours=24)
PHOTOS = {"red": "0304", "gold": "0193", "visible": "HMIIC"}
FIELDS = ("solarflux aindex kindex xray sunspots heliumline protonflux electonflux aurora "
          "latdegree solarwind magneticfield geomagfield signalnoise muf").split()


def get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "dashy-solar-card/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read(limit + 1)
        if len(body) > limit:
            raise ValueError("download is larger than expected")
        return body, r.headers


def save(path, data):
    """Write to a temporary file first, so the page never sees a half-written one."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def numbers():
    body, _ = get(FEED, 200_000)
    d = ET.fromstring(body).find("solardata")
    out = {k: (d.findtext(k) or "").strip() for k in FIELDS}
    updated = datetime.strptime(d.findtext("updated").strip(), "%d %b %Y %H%M GMT")
    out["updated"] = updated.replace(tzinfo=timezone.utc).isoformat()
    out["hf"] = [{**b.attrib, "value": (b.text or "").strip()} for b in d.iter("band")]
    out["vhf"] = [{**p.attrib, "value": (p.text or "").strip()} for p in d.iter("phenomenon")]
    if not out["solarflux"] or not out["kindex"] or len(out["hf"]) != 8 or not out["vhf"]:
        raise ValueError("feed is incomplete")
    return out


def photo(code):
    body, headers = get(PHOTO % code, 2_000_000)
    if len(body) < 5000 or body[:3] != b"\xff\xd8\xff" or b"\xff\xd9" not in body[-64:]:
        raise ValueError("not a complete JPEG")
    return body, parsedate_to_datetime(headers["Last-Modified"]).isoformat()


def muf():
    body, _ = get(MUF, 2_000_000)
    s = next(s for s in json.loads(body) if s["station"]["code"] == MUF_STATION)
    t = datetime.fromisoformat(s["time"]).replace(tzinfo=timezone.utc)
    value = float(s["mufd"])
    if not 1 < value < 100:
        raise ValueError(f"MUF reading of {value} makes no sense")
    return {"t": t.isoformat(), "mhz": round(value, 1), "cs": s.get("cs")}


def add_reading(history, new):
    """One reading per UTC hour, the last 24 hours only."""
    hours = {r["t"][:13]: r for r in history + ([new] if new else [])}
    oldest = (datetime.now(timezone.utc) - KEEP).isoformat()
    return [hours[h] for h in sorted(hours) if hours[h]["t"] > oldest]


def absorption():
    """NOAA D-RAP: highest frequency (MHz) losing 1 dB to a flare or proton event, near the station."""
    text = get(DRAP, 1_000_000)[0].decode()
    valid = next(l for l in text.splitlines() if "Product Valid At" in l).split(" : ")[1].strip()
    t = datetime.strptime(valid, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    if abs(datetime.now(timezone.utc) - t) > timedelta(hours=2):
        raise ValueError(f"absorption map is from {valid}")
    lines = [l for l in text.splitlines() if l.strip() and l[0] != "#"]
    lons = [float(x) for x in lines[0].split()]
    rows = {float(l.split("|")[0]): l.split("|")[1].split() for l in lines[1:] if "|" in l}
    row = rows[min(rows, key=lambda a: abs(a - LAT))]
    if len(row) != len(lons):
        raise ValueError("absorption map has an unexpected layout")
    value = float(row[min(range(len(lons)), key=lambda i: abs(lons[i] - LON))])
    if not 0 <= value < 100:
        raise ValueError(f"absorption reading of {value} makes no sense")
    return {"t": t.isoformat(), "mhz": value}


def luf_day(data):
    """The LUF estimate for each of the last 24 UTC hours, at half past (or now, for this hour)."""
    def number(k):
        try:
            return float(data.get(k) or 0)
        except ValueError:
            return 0.0
    spots, flux = number("sunspots"), number("solarflux")
    if flux <= 0 and spots <= 0:
        return []
    flux = flux if flux > 0 else 63.7 + 0.73 * spots      # the usual link between the two
    flare = {r["t"][:13]: r["mhz"] for r in data.get("drap24", [])}
    now, out = datetime.now(timezone.utc), []
    for back in range(23, -1, -1):
        t = min(now, (now - timedelta(hours=back)).replace(minute=30, second=0, microsecond=0))
        haf = flare.get(t.isoformat()[:13], 0)
        out.append({"t": t.isoformat(), "mhz": luf_estimate(t, flux, spots, haf), "flare": haf > 5})
    return out


def expire(folder, data, got):
    """Delete whatever has not been replaced by a new download for 24 hours."""
    now = datetime.now(timezone.utc)
    def old(name):
        return now - datetime.fromisoformat(got.setdefault(name, now.isoformat())) > KEEP
    if old("numbers"):
        for k in FIELDS + ["updated", "hf", "vhf"]:
            data.pop(k, None)
    for name in PHOTOS:
        if old(name):
            data["photos"].pop(name, None)
            try:
                os.unlink(os.path.join(folder, name + ".jpg"))
            except FileNotFoundError:
                pass
    for name in ("muf24", "drap24"):
        data[name] = add_reading(data.get(name, []), None)


def trim_log():
    """Keep one day of error messages."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fetch.log")
    try:
        with open(path, "r+") as f:
            lines = f.readlines()
            oldest = (datetime.now() - KEEP).strftime("%Y-%m-%d %H:%M")
            keep = [l for l in lines if l[:16] >= oldest and l[:2] == "20"]
            if len(keep) < len(lines):
                f.seek(0); f.writelines(keep); f.truncate()
    except FileNotFoundError:
        pass


def main(folder):
    trim_log()
    path = os.path.join(folder, "solar.json")
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data.setdefault("photos", {})
    got = data.setdefault("got", {})          # when each piece was last downloaded
    failed = False
    with ThreadPoolExecutor(6) as pool:
        jobs = {"numbers": pool.submit(numbers), "muf": pool.submit(muf),
                "drap": pool.submit(absorption)}
        jobs.update({n: pool.submit(photo, c) for n, c in PHOTOS.items()})
        for name, job in jobs.items():
            try:
                if name == "numbers":
                    data.update(job.result())
                elif name == "muf":
                    data["muf24"] = add_reading(data.get("muf24", []), job.result())
                elif name == "drap":
                    data["drap24"] = add_reading(data.get("drap24", []), job.result())
                else:
                    body, posted = job.result()
                    save(os.path.join(folder, name + ".jpg"), body)
                    data["photos"][name] = posted
                got[name] = datetime.now(timezone.utc).isoformat()
            except Exception as e:
                failed = True
                print(f"{datetime.now():%Y-%m-%d %H:%M} {name}: {e}", file=sys.stderr)
    expire(folder, data, got)
    data["luf24"] = luf_day(data)
    save(path, json.dumps(data).encode())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
