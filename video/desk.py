"""evenout desktop Shorts (9:16): the real desktop app in a browser window, filmed like a product video (video/desk.html).

Series "Matchup Breakdown": one game from tonight's slate, analysed before puck drop.

    hook   both logos, the date and the question: where is this game won?
    1      the game page: projected score, win chance
    2      Matchup tab, team ranks: the row with the biggest rank gap lights up
    3      both starting goalies: goals saved above expected
    4      a player to watch on the away side: shot profile
    5      a player to watch on the home side: skill or luck
    end    "Make your own read" on evenout.app

Every number comes from the app's own data that day; the camera pushes in on the real page (appclips.py, kind "desk").
Stats and model projections only: odds, markets, bets and the betting tabs are never on screen, so it goes to TikTok and
YouTube Shorts (YouTube gets a copy with original music, video/yt_audio.py).

    py -X utf8 video/desk.py --date 2026-12-01 [--game COL@BOS] [--music "<song.mp3>"] [--pro output/pro/latest.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import series as S  # noqa: E402

KIND = "desk"
LEAD, TAIL = .35, .2
FORBID = re.compile(r"\bodds\b|sportsbook|bookmaker|\bmarkets?\b|\bbet(s|ting|tor)?\b|parlay|wager|\bprices?\b|\block\b|\bpicks?\b", re.I)

# team ranks rows (label on the app -> how the headline and callout say it)
GAPS = [
    ("^Attack", "create more chances at 5-on-5", "5-on-5 attack", "expected goals for per 60"),
    ("^Defence", "allow fewer chances at 5-on-5", "5-on-5 defence", "expected goals against per 60"),
    ("^CF%", "control the puck", "shot attempt share", "share of 5-on-5 shot attempts"),
    ("^xGF%", "own the chance share", "expected goals share", "share of 5-on-5 expected goals"),
    ("^HDCF%", "win the slot", "high-danger chances", "share of high-danger chances"),
    ("^Power play", "have the stronger power play", "power play", "expected goals per 60 on the power play"),
    ("^Penalty kill", "have the stronger penalty kill", "penalty kill", "expected goals against per 60 short-handed"),
]


def nick(full: str) -> str:
    """'Toronto Maple Leafs' -> 'Maple Leafs', 'Utah Mammoth' -> 'Mammoth'."""
    w = full.split()
    two = {"Maple Leafs", "Red Wings", "Blue Jackets", "Golden Knights"}
    return " ".join(w[-2:]) if " ".join(w[-2:]) in two else w[-1]


def hl(words: str) -> str:
    """Mark every word pink in the headline (desk.html: *word*)."""
    return " ".join(f"*{w}*" for w in words.split())


def et_time(start: str) -> str:
    t = dt.datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone(S.ET)
    return t.strftime("%I:%M %p").lstrip("0") + " ET"


def pick_game(pg, day: str, want: str | None) -> dict | None:
    """The game named (AWAY@HOME), else tonight's best matchup: two teams likely to make the playoffs, closest win chance."""
    return pg.evaluate("""([day, want]) => {
      const up = g => !g.state || ['FUT','PRE'].includes(g.state);
      const gs = DATA.games.filter(g => up(g) && g.date === day);
      if (want) { const [a, h] = want.toUpperCase().split('@'); const g = gs.find(g => g.away === a && g.home === h); return g ? String(g.id) : null; }
      const po = t => DATA.futures?.teams?.[t]?.playoffs ?? .5;
      const sc = g => Math.min(po(g.away), po(g.home)) * (1 - Math.abs((g.default?.p_home ?? .5) - (g.default?.p_away ?? .5)));
      gs.sort((a, b) => sc(b) - sc(a));
      return gs[0] ? String(gs[0].id) : null; }""", [day, want])


def game_facts(pg, gid: str) -> dict:
    return pg.evaluate("""(gid) => {
      const g = gameById[gid], D = g.default || {};
      const gk = t => { const id = g.starters?.[t]; const x = id && (DATA.goalies?.[id] || DATA.goalies?.[String(id)]); return x ? {id: String(id), name: x.name, gsax: x.cur?.gsax ?? null, sv: x.cur?.sv ?? null, gp: x.cur?.gp ?? 0} : null; };
      const open = new Set((g.props || []).filter(x => (typeof PRO !== 'undefined' && PRO) || !x.locked).map(x => String(x.id)));   // cards the app can show
      const star = t => Object.values(DATA.players).filter(p => p.team === t && open.has(String(p.id)) && p.posg !== 'G' && p.active !== false && !p.injury && (p.toi_recent || 0) > 8)
        .map(p => ({id: String(p.id), name: p.name, pos: p.pos, pace: DATA.proj?.[p.id]?.pace ?? 0, proj: (DATA.proj?.[p.id]?.p || [])[1] ?? null,
                    gproj: (DATA.proj?.[p.id]?.g || [])[1] ?? null, gp: DATA.proj?.[p.id]?.gp ?? null}))
        .sort((a, b) => b.pace - a.pace).slice(0, 3);
      return {id: gid, away: g.away, home: g.home, away_name: g.away_name, home_name: g.home_name, venue: g.venue, start: g.start,
              proj_a: D.proj_a, proj_h: D.proj_h, p_away: D.p_away, p_home: D.p_home,
              logo_a: DATA.logos?.[g.away]?.dark || '', logo_h: DATA.logos?.[g.home]?.dark || '',
              gk_a: gk(g.away), gk_h: gk(g.home), stars_a: star(g.away), stars_h: star(g.home)}; }""", gid)


def team_ranks(pg, gid: str) -> list:
    """[(label, away value, away rank, home value, home rank)] from the Matchup tab."""
    pg.evaluate("(gid) => { go({tab: 'games', game: gid}); state.side = 'matchup'; render(); gamePage(); }", gid)
    pg.wait_for_timeout(1200)
    rows = pg.evaluate("""() => [...document.querySelectorAll('#sidebody .trbox tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim()))""")
    out = []
    for r in rows:
        if len(r) >= 5 and r[2].startswith("#") and r[4].startswith("#"):
            out.append((r[0], r[1], int(r[2][1:]), r[3], int(r[4][1:])))
    return out


def hero_clip(C, gid: str, name: str, dur: float) -> dict | None:
    """The top of the game page: both teams and the projected score; the camera eases in, the cursor finds the score."""
    pg = C.page(KIND)
    C._mode(pg, "teams")
    pg.evaluate("(gid) => { go({tab: 'games', game: gid}); state.side = 'matchup'; render(); gamePage(); window.scrollTo(0, 0); }", gid)
    C._settle(pg, 900)
    m = pg.evaluate("""() => { const h = document.querySelector('.ghero'); if (!h) return null;
        const sc = [...h.querySelectorAll('*')].find(e => /\\d\\.\\d\\d\\s*[–-]\\s*\\d\\.\\d\\d/.test(e.textContent) && e.children.length === 0);
        return {hero: __clip.box(h), score: sc ? __clip.box(sc) : null}; }""")
    if not m:
        print(f"  hero clip: game {gid} has no hero")
        return None
    hx, hy = C.mid(m["hero"])
    sx, sy = C.mid(m["score"] or m["hero"])
    cams = [(0, hx, hy, 1.0), (.4, hx, hy, 1.0), (dur * .55, sx, sy, 1.5), (dur, sx, sy, 1.62)]
    events = [(dur * .5, sx + 40, sy + 10, False)]
    return C._play(pg, KIND, name, dur, [(0, 0), (dur, 0)], events, [], {"what": "game page: projected score", "game": gid, "page": "game/hero"}, cams=cams)


def pct(x) -> str:
    return f"{round((x or 0) * 100)}%"


def build(day: dt.date, want: str | None, out_dir: Path, music: str | None, pro: dict | None, preview=None) -> Path | None:
    from appclips import AppClips
    date = day.isoformat()
    with tempfile.TemporaryDirectory() as td:
        sw = Path(td) / "desk"
        (sw / "img").mkdir(parents=True)
        C = AppClips(sw / "img", pro=pro)
        beats = []
        try:
            pg = C.page(KIND)
            gid = pick_game(pg, date, want)
            if not gid:
                if want:
                    raise LookupError(f"no game {want} on {date}")
                print(f"desk: no games on {date}")
                return None
            F = game_facts(pg, gid)
            A, H = F["away"], F["home"]
            an, hn = nick(F["away_name"]), nick(F["home_name"])
            ranks = team_ranks(pg, gid)
            print(f"desk: {A} @ {H} ({gid}), {len(ranks)} team rank rows")

            def add(clip, kick, title, call):
                if not clip:
                    return
                if FORBID.search(title + " " + json.dumps(call)):
                    raise SystemExit(f"betting word in on-screen text: {title} / {call}")
                beats.append({"src": f"img/{clip['dir']}/", "n": clip["n"], "dur": clip["dur"], "url": clip["url"].replace("https://", ""),
                              "kick": kick, "title": title, "call": call})

            # 1 the projection
            fav, fp = (an, F["p_away"]) if (F["p_away"] or 0) >= (F["p_home"] or 0) else (hn, F["p_home"])
            city = F["home_name"][: -len(hn)].strip() or H
            add(hero_clip(C, gid, "b1", 5.6), "The projection", f"What the model expects in {city}",
                {"big": f"{F['proj_a']:.2f} – {F['proj_h']:.2f}", "lab": "Projected goals", "sub": f"Win chance: {A} {pct(F['p_away'])} · {H} {pct(F['p_home'])}",
                 "color": S.team_color(A if fav == an else H)})
            # 2 the biggest gap in the team ranks
            best = None
            for rx, verb, short, unit in GAPS:
                row = next((r for r in ranks if re.search(rx, r[0])), None)
                if row and (best is None or abs(row[2] - row[4]) > abs(best[1][2] - best[1][4])):
                    best = ((rx, verb, short, unit), row)
            if best:
                (rx, verb, short, unit), (lab, va, ra, vh, rh) = best
                side, team = (A, an) if ra < rh else (H, hn)
                add(C.game(gid, "teams", kind=KIND, name="b2", focus=rx.lstrip("^"), dur=6.0), "Where it's won",
                    f"The {hl(team)} {verb}",
                    {"big": f"#{min(ra, rh)} vs #{max(ra, rh)}", "count": False,
                     "lab": f"{team} #{min(ra, rh)}, {an if team == hn else hn} #{max(ra, rh)} in the league",
                     "sub": f"{short.capitalize()}: {A} {va} · {H} {vh}", "color": S.team_color(side)})
            # 3 the goalies
            ga, gh = F["gk_a"], F["gk_h"]
            if ga and gh and ga["gsax"] is not None and gh["gsax"] is not None:
                side, g = (A, ga) if ga["gsax"] >= gh["gsax"] else (H, gh)
                add(C.game(gid, "goalies", kind=KIND, name="b3", focus=side, dur=6.0), "In net",
                    f"The goalie edge: {hl(g['name'].split()[-1])}",
                    {"big": f"{ga['gsax']:+.1f} / {gh['gsax']:+.1f}", "lab": "Goals saved above expected", "count": False,
                     "sub": f"{ga['name']} ({A}) vs {gh['name']} ({H}), this season", "color": S.team_color(side)})
            # 4 + 5 one player to watch on each side
            for k, (team, stars, box, kick, ttl) in enumerate([(A, F["stars_a"], "shots", f"{A} · player to watch", "How {n} gets his chances"),
                                                                (H, F["stars_h"], "luck", f"{H} · player to watch", "{n}: skill or luck?")]):
                for p in stars:
                    try:
                        c = C.card(p["id"], box, kind=KIND, name=f"b{4 + k}", prefer_game=gid, dur=6.0)
                    except Exception as e:  # noqa: BLE001  (a card the app can't open is skipped)
                        print(f"  card {p['name']}: {str(e).splitlines()[0][:120]}")
                        c = None
                    if c:
                        last = p["name"].split()[-1]
                        add(c, kick, ttl.format(n=hl(last)),
                            {"big": f"{p['pace']:.0f}", "lab": f"{p['name']}: points pace per 82 games",
                             "sub": f"Projected {p['proj']} points this season" if p.get("proj") else "", "color": S.team_color(team)})
                        break
        finally:
            C.close()
        if len(beats) < 3:
            print(f"desk: only {len(beats)} clips, no video")
            return None
        intro = 2.6
        t = intro
        for b in beats:
            b["a"], b["lead"] = t, LEAD
            b["b"] = t + LEAD + b["dur"] + TAIL
            t = b["b"]
        start = F.get("start") or f"{date}T23:00:00Z"
        spec = {"series": "matchup", "badge": "Matchup Breakdown", "day": f"{S.short_day(day)} · {et_time(start)}",
                "meta": f"{S.short_day(day)} · {et_time(start)} · {F.get('venue') or ''}".strip(" ·"),
                "hook": f"{F['away_name']} at {F['home_name']}:<br><b>where is this game won?</b>",
                "away": {"abbr": A, "name": F["away_name"], "logo": F["logo_a"], "color": S.team_color(A)},
                "home": {"abbr": H, "name": F["home_name"], "logo": F["logo_h"], "color": S.team_color(H)},
                "beats": beats, "parts": beats,
                "timing": {"intro": intro, "outroAt": t, "total": t + 4.6, "beat": .5},
                "end": {"l1": "Make your own read.", "l3": "The full preview, every line, every player: free on evenout.app",
                        "l4": "December: Pro is free until 31 Dec", "l5": "Stats and model projections from NHL game data"}}
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"matchup-{date}-{A.lower()}-{H.lower()}"
        print(f"desk: {len(beats)} beats, {spec['timing']['total']:.1f}s -> {name}")
        S.render_video(spec, sw, out_dir / name, seed=f"matchup|{date}|{gid}", music_file=music, template="desk.html",
                       preview=preview)
    if preview:
        return None
    # captions (stats only) + manifest items for both platforms
    title = f"{F['away_name']} vs {F['home_name']}: the matchup in 45 seconds"
    body = (f"{F['away_name']} at {F['home_name']} tonight: where the game is won, both goalies, and one player to watch on each side. "
            "Every number from evenout's own data before puck drop.")
    tags = f"#NHL #hockey #NHLstats #{an.replace(' ', '')} #{hn.replace(' ', '')}"
    man_p = out_dir / "manifest.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {"date": date, "items": []}
    man["items"] = [i for i in man["items"] if i.get("id") != name]
    rel = lambda q: str(Path(q).resolve().relative_to(S.ROOT)).replace("\\", "/")
    for plat, c in {"youtube": {"title": f"{title} #Shorts"[:100], "tags": ["NHL", "hockey", "NHLstats", an, hn, "evenout"],
                                "description": f"{body}\n\nExplore it free: https://{S.SITE}/app/game/{gid}?ref=yt\n\n{tags}"},
                    "tiktok": {"caption": f"{title}\n\n{body}\n\nFull preview free: {S.SITE} (link in bio)\n{tags} #hockeytok"}}.items():
        if FORBID.search(json.dumps(c)):
            raise SystemExit(f"betting word in the {plat} caption")
        man["items"].append({"id": name, "series": "matchup", "platform": plat, "file": rel(out_dir / f"{name}.mp4"),
                             "cover": rel(out_dir / f"{name}-cover.jpg"), **c})
    man_p.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
    print("video:", out_dir / f"{name}.mp4")
    return out_dir / f"{name}.mp4"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(S.ET).date().isoformat())
    ap.add_argument("--game", help="AWAY@HOME, e.g. COL@BOS (default: tonight's best matchup)")
    ap.add_argument("--out", default=str(S.ROOT / "video" / "out"))
    ap.add_argument("--music", default=os.environ.get("VIDEO_MUSIC_PATH"))
    ap.add_argument("--pro", default=str(S.ROOT / "output" / "pro" / "latest.json"), help="Pro data json (the app as a Pro user sees it)")
    ap.add_argument("--preview", help="comma-separated times: still frames only")
    a = ap.parse_args()
    day = dt.date.fromisoformat(a.date)
    pro = json.loads(Path(a.pro).read_text(encoding="utf-8")) if a.pro and Path(a.pro).is_file() else None
    mf = a.music if a.music and Path(a.music).is_file() else None
    want = a.game or json.loads((HERE / "desk_plan.json").read_text(encoding="utf-8")).get("matchup", {}).get(a.date)
    prev = [float(x) for x in a.preview.split(",")] if a.preview else None
    try:
        build(day, want, Path(a.out) / a.date, mf, pro, preview=prev)
    except LookupError as e:          # the plan's game is not on the app (postponed, moved): tonight's best matchup instead
        if a.game:
            raise SystemExit(str(e))
        print(f"desk: {e}; using tonight's best matchup")
        build(day, None, Path(a.out) / a.date, mf, pro, preview=prev)


if __name__ == "__main__":
    main()
