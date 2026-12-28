"""Estimated LUF (lowest usable frequency) for SSB voice at 100 watts. See luf_estimate()."""
import math
from datetime import datetime, timedelta, timezone

LAT, LON = 42.6, -71.5           # Millstone Hill, the same place as the MUF reading
PATH_KM = 3000                   # the same path length as the MUF reading
POWER_DBW = 20.0                 # 100 watts
NEEDED_SNR = 48.0                # dB-Hz, "just usable" SSB voice with fading: ITU-R F.339
NOISE = (67.2, 27.7)             # rural man-made noise, c - d*log10(MHz): ITU-R P.372
GYRO = 1.35                      # MHz, about the vertical part of Earth's magnetic field there
BOUNCE_DB = 2.0                  # loss at each ground bounce between hops
# Read from CCIR Report 252-2 Supplement, Figures 8 and 9, at a modified dip latitude of 54 degrees
AT = (560, 467, 380, 331, 325, 327, 325, 335, 342, 338, 350, 530)
P_EXP = (1.30, 1.41, 1.43, 1.44, 1.42, 1.41, 1.41, 1.42, 1.43, 1.43, 1.40, 1.32)
# Figure 7: how much of the absorbing layer a wave goes through, against its ratio to foE
PHI = ((0, .38), (.2, .47), (.4, .59), (.6, .77), (.8, 1.04), (.9, 1.27), (.98, 1.65), (1.03, 1.95),
       (1.1, 1.57), (1.2, 1.37), (1.4, 1.19), (1.6, 1.10), (1.8, 1.06), (2.2, 1.02), (4, 1.0))


def sun_angle(t):
    """Degrees between the sun and straight up."""
    day = t.timetuple().tm_yday + t.hour / 24
    g = 2 * math.pi * (day - 1) / 365
    decl = (.006918 - .399912 * math.cos(g) + .070257 * math.sin(g) - .006758 * math.cos(2 * g)
            + .000907 * math.sin(2 * g))
    eot = 229.18 * (.000075 + .001868 * math.cos(g) - .032077 * math.sin(g)
                    - .014615 * math.cos(2 * g) - .040849 * math.sin(2 * g))
    minutes = t.hour * 60 + t.minute + eot + 4 * LON
    h, lat = math.radians(minutes / 4 - 180), math.radians(LAT)
    return math.degrees(math.acos(math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(h)))


def fo_e(t, flux, spots):
    """E-layer critical frequency, MHz (Muggleton; equations 6 to 9 of the report)."""
    lowest = (.017 * (1 + .0098 * spots) ** 2) ** .25
    x = sun_angle(t - timedelta(minutes=3))
    if x >= 90:
        return lowest               # the short fade after sunset is left out: it makes no difference here
    if x > 73:
        x -= 6.27e-13 * (x - 50) ** 8
    noon = min(sun_angle(t.replace(hour=0, minute=0) + timedelta(minutes=10 * i)) for i in range(144))
    c = math.cos(math.radians(LAT))
    e4 = ((1 + .0094 * (flux - 66)) * math.cos(math.radians(noon)) ** (.11 - .49 * c)
          * (92 + 35 * c) * max(0, math.cos(math.radians(x))) ** 1.2)
    return max(lowest, e4 ** .25)


def phi(r):
    for (a, ya), (b, yb) in zip(PHI, PHI[1:]):
        if r <= b:
            return ya + (yb - ya) * (r - a) / (b - a)
    return 1.0


def snr(f, t, foe, spots, haf):
    """Best signal-to-noise (dB-Hz) over the possible 1- to 4-hop paths."""
    x, best = sun_angle(t), -999.0
    m = t.month - 1
    day = AT[m] * max(0, math.cos(math.radians(min(.881 * x, 90)))) ** P_EXP[m] if x < 100 else 0
    for hops in (1, 2, 3, 4):
        half = PATH_KM / hops / 2 / 6371
        for height, layer in ((300, "F"), (110, "E")):
            up = math.atan((math.cos(half) - 6371 / (6371 + height)) / math.sin(half))
            if up < math.radians(1.5):
                continue
            cos_i = math.sqrt(1 - (.985 * math.cos(up)) ** 2)
            ratio = f * cos_i / foe
            if (layer == "F") == (ratio < 1):      # below foE a wave turns back at E, above it goes on to F
                continue
            loss = phi(ratio) * day * (1 + .0067 * spots) / cos_i / (f + GYRO) ** 2
            loss = max(loss, (7 + .019 * PATH_KM / hops) * (1 + .015 * spots) / (f * f + 10))
            if haf > 5:                            # flares and proton events only: NOAA D-RAP
                loss += (haf / f) ** 1.5 / cos_i
            length = hops * 2 * math.sin(half) * (6371 + height) / math.cos(up)
            total = 32.4 + 20 * math.log10(f * length) + hops * loss + (hops - 1) * BOUNCE_DB
            best = max(best, POWER_DBW - total + 204 - NOISE[0] + NOISE[1] * math.log10(f))
    return best


def luf_estimate(t, flux, spots, haf=0.0):
    """Lowest frequency (MHz) from which voice stays readable all the way up. None: not even at 30 MHz."""
    foe, f, found = fo_e(t, flux, spots), 30.0, None
    while f >= 1.8:
        if snr(f, t, foe, spots, haf) < NEEDED_SNR:
            break
        found = f
        f = round(f - .1, 1)
    return found
