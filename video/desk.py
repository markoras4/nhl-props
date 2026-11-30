"""evenout desktop Shorts (9:16): the real desktop app in a browser window, filmed like a product video (video/desk.html).

Every number comes from the app's own data that day; the camera pushes in on the real page (appclips.py, kind "desk").
Stats and model projections only: odds, markets, bets and the betting tabs are never on screen, so these go to TikTok and
YouTube Shorts (YouTube gets a copy with original music, video/yt_audio.py). The December plan (video/desk_plan.json)
says which series runs on which date.

Series
  matchup  Matchup Breakdown (slot A, every game day): tonight's headline game. Projected score and win chance, the
           biggest team-rank gap, both goalies, one player to watch on each side.
  lens     Player Lens: one player before his game. Season projection, shot profile, skill or luck, game by game.
  lab      League Lab: one Players explorer chart for the whole league (forwards, defencemen or teams), the standouts
           named on the chart, then the ranked list under it.

    py -X utf8 video/desk.py --date 2026-12-01                 # everything the plan has for the date
    py -X utf8 video/desk.py --date 2026-12-03 --series lens [--game FLA@TOR]
    py -X utf8 video/desk.py --date 2026-12-04 --series lab --topic vol-F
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


class Beats(list):
    """The video's app beats; every on-screen word is checked for betting words."""

    def add(self, clip, kick: str, title: str, call: dict):
        if not clip:
            return
        if FORBID.search(title + " " + kick + " " + json.dumps(call)):
            raise SystemExit(f"betting word in on-screen text: {kick} / {title} / {call}")
        self.append({"src": f"img/{clip['dir']}/", "n": clip["n"], "dur": clip["dur"], "url": clip["url"].replace("https://", ""),
                     "kick": kick, "title": title, "call": call})


# ------------------------------------------------------------------ Matchup Breakdown
def matchup(C, pg, date: str, want: str | None) -> dict | None:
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
    print(f"desk matchup: {A} @ {H} ({gid}), {len(ranks)} team rank rows")
    B = Beats()
    fav = A if (F["p_away"] or 0) >= (F["p_home"] or 0) else H
    city = F["home_name"][: -len(hn)].strip() or H
    B.add(hero_clip(C, gid, "b1", 5.6), "The projection", f"What the model expects in {city}",
          {"big": f"{F['proj_a']:.2f} – {F['proj_h']:.2f}", "lab": "Projected goals", "sub": f"Win chance: {A} {pct(F['p_away'])} · {H} {pct(F['p_home'])}",
           "color": S.team_color(fav)})
    best = None
    for rx, verb, short, unit in GAPS:
        row = next((r for r in ranks if re.search(rx, r[0])), None)
        if row and (best is None or abs(row[2] - row[4]) > abs(best[1][2] - best[1][4])):
            best = ((rx, verb, short, unit), row)
    if best:
        (rx, verb, short, unit), (lab, va, ra, vh, rh) = best
        side, team = (A, an) if ra < rh else (H, hn)
        B.add(C.game(gid, "teams", kind=KIND, name="b2", focus=rx.lstrip("^"), dur=6.0), "Where it's won", f"The {hl(team)} {verb}",
              {"big": f"#{min(ra, rh)} vs #{max(ra, rh)}", "count": False,
               "lab": f"{team} #{min(ra, rh)}, {an if team == hn else hn} #{max(ra, rh)} in the league",
               "sub": f"{short.capitalize()}: {A} {va} · {H} {vh}", "color": S.team_color(side)})
    ga, gh = F["gk_a"], F["gk_h"]
    if ga and gh and ga["gsax"] is not None and gh["gsax"] is not None:
        side, g = (A, ga) if ga["gsax"] >= gh["gsax"] else (H, gh)
        B.add(C.game(gid, "goalies", kind=KIND, name="b3", focus=side, dur=6.0), "In net", f"The goalie edge: {hl(g['name'].split()[-1])}",
              {"big": f"{ga['gsax']:+.1f} / {gh['gsax']:+.1f}", "lab": "Goals saved above expected", "count": False,
               "sub": f"{ga['name']} ({A}) vs {gh['name']} ({H}), this season", "color": S.team_color(side)})
    for k, (team, stars, box, kick, ttl) in enumerate([(A, F["stars_a"], "shots", f"{A} · player to watch", "How {n} gets his chances"),
                                                        (H, F["stars_h"], "luck", f"{H} · player to watch", "{n}: skill or luck?")]):
        for p in stars:
            c = safe_card(C, p, box, f"b{4 + k}", gid)
            if c:
                B.add(c, kick, ttl.format(n=hl(p["name"].split()[-1])),
                      {"big": f"{p['pace']:.0f}", "lab": f"{p['name']}: points pace per 82 games",
                       "sub": f"Projected {p['proj']} points this season" if p.get("proj") else "", "color": S.team_color(team)})
                break
    start = F.get("start") or f"{date}T23:00:00Z"
    day = dt.date.fromisoformat(date)
    title = f"{F['away_name']} vs {F['home_name']}: the matchup in 45 seconds"
    return {"series": "matchup", "badge": "Matchup Breakdown", "beats": B, "name": f"matchup-{date}-{A.lower()}-{H.lower()}",
            "day": f"{S.short_day(day)} · {et_time(start)}", "meta": f"{S.short_day(day)} · {et_time(start)} · {F.get('venue') or ''}".strip(" ·"),
            "hook": f"{F['away_name']} at {F['home_name']}:<br><b>where is this game won?</b>",
            "away": {"abbr": A, "name": F["away_name"], "logo": F["logo_a"], "color": S.team_color(A)},
            "home": {"abbr": H, "name": F["home_name"], "logo": F["logo_h"], "color": S.team_color(H)},
            "end1": "Make your own read.", "end3": "The full preview, every line, every player: free on evenout.app",
            "title": title, "link": f"app/game/{gid}",
            "body": (f"{F['away_name']} at {F['home_name']} tonight: where the game is won, both goalies, and one player to watch on each side. "
                     "Every number from evenout's own data before puck drop."),
            "tags": ["NHL", "hockey", "NHLstats", an.replace(" ", ""), hn.replace(" ", "")]}


def safe_card(C, p: dict, box: str, name: str, gid=None, dur: float = 6.0):
    try:
        return C.card(p["id"], box, kind=KIND, name=name, prefer_game=gid, dur=dur)
    except Exception as e:  # noqa: BLE001  (a card the app can't open is skipped)
        print(f"  card {p['name']} ({box}): {str(e).splitlines()[0][:120]}")
        return None


# ------------------------------------------------------------------ Player Lens
def lens_pick(pg, date: str, game: str | None) -> list:
    """Candidates for Player Lens, best first: in the plan's game (or tonight's slate, or the league when there are no
    games), skaters whose card the app can show, the most interesting finishing (goals vs expected) among the top scorers,
    skipping each team's top scorer (he is in Matchup Breakdown)."""
    return pg.evaluate("""([day, want]) => {
      const up = g => !g.state || ['FUT','PRE'].includes(g.state);
      let gs = DATA.games.filter(g => up(g) && g.date === day);
      if (want) { const [a, h] = want.toUpperCase().split('@'); const g = gs.find(g => g.away === a && g.home === h); if (g) gs = [g]; }
      const teams = new Set(gs.flatMap(g => [g.away, g.home]));
      const open = new Set(gs.flatMap(g => (g.props || []).filter(x => (typeof PRO !== 'undefined' && PRO) || !x.locked).map(x => String(x.id))));
      const all = !gs.length;
      let ps = Object.values(DATA.players).filter(p => p.posg !== 'G' && p.active !== false && !p.injury && (p.toi_recent || 0) > 10
                 && (all || (teams.has(p.team) && open.has(String(p.id)))))
        .map(p => ({id: String(p.id), name: p.name, team: p.team, pos: p.pos, posg: p.posg, pace: DATA.proj?.[p.id]?.pace ?? 0,
                    proj: (DATA.proj?.[p.id]?.p || [])[1] ?? null, gproj: (DATA.proj?.[p.id]?.g || [])[1] ?? null,
                    finish: p.rates?.finish ?? 1, s60: p.rates?.s60 ?? null, xg60: p.rates?.xg60 ?? null,
                    sh: p.rates?.recent_sh ?? null, csh: p.rates?.career_sh ?? null, lsh: p.rates?.lg_sh ?? null, form: p.form || null,
                    game: (gs.find(g => g.home === p.team || g.away === p.team) || {}).id}));
      ps.sort((a, b) => b.pace - a.pace);
      const topOf = new Set(); const skip = new Set();
      if (!all) for (const p of ps) { if (!topOf.has(p.team)) { topOf.add(p.team); skip.add(p.id); } }
      const pool = ps.filter(p => !skip.has(p.id)).slice(0, all ? 10 : 8);
      pool.sort((a, b) => Math.abs(Math.log(b.finish || 1)) - Math.abs(Math.log(a.finish || 1)));
      return pool.map(p => ({...p, game: p.game ? String(p.game) : null})); }""", [date, game])


def lens(C, pg, date: str, game: str | None) -> dict | None:
    cands = lens_pick(pg, date, game)
    for p in cands[:4]:
        B = Beats()
        last = p["name"].split()[-1]
        col = S.team_color(p["team"])
        gid = p.get("game")
        print(f"desk lens: {p['name']} ({p['team']})")
        B.add(safe_card(C, p, "proj", "l1", gid, 6.5), "Season projection", f"Where {hl(last)}'s season is heading",
              {"big": f"{p['proj']}" if p.get("proj") else f"{p['pace']:.0f}", "lab": "Projected points this season",
               "sub": f"{p['gproj']} goals projected · on pace for {p['pace']:.0f} per 82" if p.get("gproj") else f"On pace for {p['pace']:.0f} per 82",
               "color": col})
        if p.get("s60"):
            B.add(safe_card(C, p, "shots", "l2", gid, 6.5), "Shot profile", f"How {hl(last)} gets his chances",
                  {"big": f"{p['s60']:.1f}", "lab": "Shots per 60 minutes", "sub": f"{p['xg60']:.2f} expected goals per 60" if p.get("xg60") else "", "color": col})
        if p.get("sh") is not None and p.get("csh") is not None:
            hot = (p["finish"] or 1) >= 1
            B.add(safe_card(C, p, "luck", "l3", gid, 6.5), "Skill or luck", f"Is {hl(last)} {'running hot' if hot else 'due to bounce back'}?",
                  {"big": f"{p['sh'] * 100:.1f}%", "lab": "Recent shooting %", "count": False,
                   "sub": f"Career {p['csh'] * 100:.1f}% · league {p['lsh'] * 100:.1f}%" if p.get("lsh") else f"Career {p['csh'] * 100:.1f}%", "color": col})
        f = p.get("form") or {}
        if f.get("gp"):
            B.add(safe_card(C, p, "gbg", "l4", gid, 6.5), "Game by game", f"{hl(last)}, game by game",
                  {"big": f"{f.get('p', 0)} pts", "lab": f"Last {f['gp']} games", "count": False,
                   "sub": f"{f.get('g', 0)} goals · {f.get('a', 0)} assists · {f.get('s', 0)} shots", "color": col})
        if len(B) >= 3:
            logo = pg.evaluate("(t) => DATA.logos?.[t]?.dark || ''", p["team"])
            day = dt.date.fromisoformat(date)
            title = f"{p['name']}: skill or luck? The numbers behind his season"
            return {"series": "lens", "badge": "Player Lens", "beats": B, "name": f"lens-{date}-{last.lower()}",
                    "day": S.short_day(day), "subject": {"logo": logo, "title": p["name"], "sub": f"{p['team']} · {p['pos']}", "color": col},
                    "hook": f"Is <b>{p['name'].split()[-1]}</b>'s season real?",
                    "end1": "Open any player.", "end3": "Projection, shot profile, skill or luck, every game: free on evenout.app",
                    "title": title, "link": "app",
                    "body": f"{p['name']} before tonight: season projection, shot profile, skill or luck and every game this season, on evenout.",
                    "tags": ["NHL", "hockey", "NHLstats", p["name"].replace(" ", "")]}
        print(f"  {p['name']}: only {len(B)} sections could be shown, next player")
    return None


# ------------------------------------------------------------------ League Lab (Players explorer)
LAB_POS = {"F": "Forwards", "D": "Defencemen", "all": "All"}


def lab_setup(pg, t: dict) -> dict | None:
    """Put the explorer in the topic's state (mode, preset, axes, position); returns the clickable controls, the chart,
    the named standouts on it and the ranked list under it."""
    return pg.evaluate("""(T) => {
      go({tab: 'explore'});
      const click = (sel) => { const e = document.querySelector(sel); if (e) e.click(); return !!e; };
      if (T.mode) click(`#exmode [data-k="${T.mode}"]`);
      if (T.preset) click(`#expre [data-k="${T.preset}"]`);
      const setSel = (id, label) => { const s = document.querySelector(id); if (!s || !label) return;
        const o = [...s.options].find(o => o.textContent.trim().toLowerCase() === label.toLowerCase()); if (o) { s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); } };
      setSel('#exy', T.y); setSel('#exx', T.x);
      const pos = [...document.querySelectorAll('.exctl button')].find(b => b.dataset.k === (T.pos || 'all'));
      if (pos) pos.click();
      const q = document.querySelector('#exq'); if (q) { q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); }
      return true; }""", t)


def lab_measure(pg, t: dict) -> dict | None:
    return pg.evaluate("""(T) => {
      const box = e => e ? __clip.box(e) : null;
      const chart = document.querySelector('#exchart'); if (!chart) return null;
      const labels = [...chart.querySelectorAll('text')].filter(e => /[A-Za-z]{3,}/.test(e.textContent) && !/\\//.test(e.textContent) && e.getBoundingClientRect().width > 8)
        .map(e => ({t: e.textContent.trim(), b: box(e)}));
      const lists = [...document.querySelectorAll('#main .exwrap .box')].filter(b => b !== chart.closest('.box'));
      const L = lists[0];
      let rows = [], head = '';
      if (L) { const lines = L.innerText.split('\\n').map(s => s.trim()).filter(Boolean); head = lines[0] || '';
        let cur = null;
        for (let i = 1; i < lines.length; i++) { const s = lines[i];
          if (/^\\d{1,2}$/.test(s) && lines[i + 1]) { cur = {rank: +s, name: lines[i + 1], meta: lines[i + 2] || '', vals: []}; rows.push(cur); i += 2; continue; }
          if (cur && i + 1 < lines.length && /^[A-Z][A-Z0-9 /%.−+-]+$/.test(s)) { cur.vals.push([s, lines[i + 1]]); i++; } } }
      const pre = T.preset ? document.querySelector(`#expre [data-k="${T.preset}"]`) : null;
      const posb = [...document.querySelectorAll('.exctl button')].find(b => b.dataset.k === (T.pos || 'all'));
      const modeb = T.mode ? document.querySelector(`#exmode [data-k="${T.mode}"]`) : null;
      return {chart: box(chart), labels, list: box(L), head, rows: rows.slice(0, 5), pre: box(pre), pos: box(posb), mode: box(modeb),
              ctl: box(document.querySelector('#expre')), n: chart.querySelectorAll('circle').length,
              story: (document.querySelector('#exstory')?.innerText || '').trim(),
              ax: {x: document.querySelector('#exx')?.selectedOptions[0]?.textContent, y: document.querySelector('#exy')?.selectedOptions[0]?.textContent}}; }""", t)


def lab(C, pg, date: str, topic: str) -> dict | None:
    T = json.loads((HERE / "desk_plan.json").read_text(encoding="utf-8")).get("lab_topics", {}).get(topic)
    if not T:
        raise SystemExit(f"no League Lab topic {topic!r} in desk_plan.json")
    K = __import__("appclips").KINDS[KIND]
    C._mode(pg, None)
    # the start state: the default view; the clicks in the first beat set the topic
    pg.evaluate("() => { go({tab: 'explore'}); window.scrollTo(0, 0); }")
    C._settle(pg, 900)
    lab_setup(pg, {"mode": "players", "preset": "luck", "pos": "all"})
    C._settle(pg, 500)
    m0 = lab_measure(pg, T)              # the controls where they stand before the clicks
    lab_setup(pg, T)
    C._settle(pg, 700)
    m = lab_measure(pg, T)
    if not m or not m["chart"] or m["n"] < 10:
        print(f"desk lab: the explorer has no chart for {topic}")
        return None
    print(f"desk lab {topic}: {m['n']} dots, axes {m['ax']}, list '{m['head']}' ({len(m['rows'])} rows), labels {[l['t'] for l in m['labels']][:6]}")
    B = Beats()
    ch = m["chart"]
    chx, chy = C.mid(ch)
    ych = max(0.0, ch["y"] + ch["h"] / 2 - K["vh"] / 2)          # the chart centred in the window
    who = T.get("who", "players")
    # 1 the clicks: preset (or axes), position filter, then the whole chart
    acts, events, cams = [], [], [(0, chx, ch["y"] - 120, 1.0)]
    tt = .9
    steps = []                            # each click applies its own part of the topic
    if T.get("mode"):
        steps.append(((m0 or m).get("mode"), {"mode": T["mode"]}))
    if T.get("preset") or T.get("x") or T.get("y"):
        steps.append(((m0 or m).get("pre") if T.get("preset") else (m0 or m).get("ctl"), {k: T[k] for k in ("preset", "x", "y") if T.get(k)}))
    if T.get("pos", "all") != "all":
        steps.append(((m0 or m).get("pos"), {"pos": T["pos"]}))
    for b, part in steps:
        if b:
            bx, by = C.mid(b)
            events.append((tt, bx, by, True))
            cams += [(tt - .45, bx, by, 1.55), (tt + .35, bx, by, 1.55)]
        acts.append((tt, f"() => {{ const T = {json.dumps(part)}; " + LAB_APPLY + " }"))
        tt += 1.0
    t_end = max(tt + 1.6, 5.2)
    keys = [(0, 0), (max(.1, tt - .2), 0), (tt + .9, ych), (t_end, ych)]
    cams += [(tt + .9, chx, ch["y"] + ch["h"] / 2, 1.0), (t_end, chx, ch["y"] + ch["h"] / 2, 1.05)]
    C._mode(pg, None)
    lab_setup(pg, {"mode": "players", "preset": "luck", "pos": "all"})
    pg.evaluate("() => window.scrollTo(0, 0)")
    C._settle(pg, 500)
    c1 = C._play(pg, KIND, "x1", t_end, keys, events, acts, {"what": f"explorer: {topic}", "page": "explore"}, cams=cams)
    B.add(c1, T["kick"], T["title"], {"big": f"{m['n']}", "lab": f"{T['group']} on one chart", "sub": f"{m['ax']['y']} vs {m['ax']['x']}", "color": "#ff4fa8"})
    # 2-3 the standouts the chart names: the camera goes to each label, the cursor points at it
    lab_setup(pg, T)
    pg.evaluate(f"() => window.scrollTo(0, {int(ych)})")
    C._settle(pg, 500)
    rows = m["rows"]
    used = 0
    for r in rows:
        if used >= 2:
            break
        last = r["name"].split()[-1]
        lb = next((l for l in m["labels"] if l["t"] == last or l["t"] == r["name"] or l["t"] in r["name"].split()), None)
        if not lb:
            continue
        lx, ly = C.mid(lb["b"])
        d = 5.4
        cams = [(0, chx, ch["y"] + ch["h"] / 2, 1.0), (.3, chx, ch["y"] + ch["h"] / 2, 1.0), (1.9, lx, ly, 2.0), (d, lx, ly, 2.1)]
        c = C._play(pg, KIND, f"x{2 + used}", d, [(0, ych), (d, ych)], [(1.8, lx - 10, ly + 14, False)], [], {"what": f"explorer label {last}"}, cams=cams)
        vals = r.get("vals") or []
        big = vals[1][1] if len(vals) > 1 else (vals[0][1] if vals else "")
        sub = " · ".join(f"{k.capitalize()} {v}" for k, v in vals[:2])
        B.add(c, f"#{r['rank']} · {m['head'].capitalize()}" if m["head"] else f"#{r['rank']}", f"{hl(r['name'])}",
              {"big": big, "lab": r["meta"].split("·")[0].strip() + (f" · {vals[1][0].capitalize()}" if len(vals) > 1 else ""), "sub": sub, "count": False,
               "color": S.team_color(r["meta"].split("·")[0].strip()) if r.get("meta") else "#ff4fa8"})
        used += 1
    # 4 the ranked list under the chart
    if m["list"]:
        L = m["list"]
        yl = max(0.0, L["y"] - 90)
        lx, ly = C.mid(L)
        d = 6.0
        top3 = {"x": L["x"], "y": L["y"], "w": L["w"], "h": min(L["h"], 320)}
        tx, ty = C.mid(top3)
        cams = [(0, lx, ly, 1.0), (.4, lx, ly, 1.0), (2.0, tx, ty, C.fit(top3, KIND, pad=30, zmax=1.8))]
        acts = [(1.2, "() => { const b = [...document.querySelectorAll('#main .exwrap .box')].filter(b => !b.querySelector('#exchart'))[0]; if (b) b.classList.add('__hl'); }")]
        c = C._play(pg, KIND, "x4", d, [(0, ych), (1.4, yl), (d, yl)], [], acts, {"what": "explorer list"}, cams=cams)
        names = ", ".join(r["name"].split()[-1] for r in rows[:3])
        B.add(c, "The list", f"{m['head'].capitalize() if m['head'] else 'Top of the league'}",
              {"big": "Top 10", "count": False, "lab": names, "sub": re.split(r"(?<=[.!?])\s", m["story"])[0][:120], "color": "#b794ff"})
    if len(B) < 3:
        print(f"desk lab: only {len(B)} beats")
        return None
    day = dt.date.fromisoformat(date)
    return {"series": "lab", "badge": "League Lab", "beats": B, "name": f"lab-{date}-{topic}", "day": S.short_day(day),
            "subject": {"logo": "", "title": T["hook_title"], "sub": T["hook_sub"], "color": "#ff4fa8"},
            "hook": T["hook"], "end1": "Build your own chart.", "end3": "Any two stats, every player and team: free on evenout.app",
            "title": T["yt_title"], "link": "app/explore",
            "body": f"{T['hook_sub']}: {m['ax']['y']} vs {m['ax']['x']} for every {T['group'].lower()[:-1] if T['group'].endswith('s') else T['group'].lower()} in the NHL. Find your team's players in the comments.",
            "tags": ["NHL", "hockey", "NHLstats", "NHLanalytics"]}


# the topic's state, applied in the page during the first beat (the same steps as lab_setup)
LAB_APPLY = """
  const click = (sel) => { const e = document.querySelector(sel); if (e) e.click(); };
  if (T.mode) click(`#exmode [data-k="${T.mode}"]`);
  if (T.preset) click(`#expre [data-k="${T.preset}"]`);
  const setSel = (id, label) => { const s = document.querySelector(id); if (!s || !label) return;
    const o = [...s.options].find(o => o.textContent.trim().toLowerCase() === label.toLowerCase()); if (o) { s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); } };
  setSel('#exy', T.y); setSel('#exx', T.x);
  if (T.pos) { const pos = [...document.querySelectorAll('.exctl button')].find(b => b.dataset.k === T.pos); if (pos) pos.click(); }
"""


# ------------------------------------------------------------------ render + manifest
def build(series: str, day: dt.date, arg: str | None, out_dir: Path, music: str | None, pro: dict | None, preview=None) -> Path | None:
    from appclips import AppClips
    date = day.isoformat()
    with tempfile.TemporaryDirectory() as td:
        sw = Path(td) / "desk"
        (sw / "img").mkdir(parents=True)
        C = AppClips(sw / "img", pro=pro)
        try:
            pg = C.page(KIND)
            V = {"matchup": matchup, "lens": lens, "lab": lab}[series](C, pg, date, arg)
        finally:
            C.close()
        if not V or len(V["beats"]) < 3:
            print(f"desk {series}: not enough to show, no video")
            return None
        beats = V["beats"]
        intro = 2.6
        t = intro
        for b in beats:
            b["a"], b["lead"] = t, LEAD
            b["b"] = t + LEAD + b["dur"] + TAIL
            t = b["b"]
        spec = {"series": V["series"], "badge": V["badge"], "day": V["day"], "meta": V.get("meta", ""), "hook": V["hook"],
                "away": V.get("away"), "home": V.get("home"), "subject": V.get("subject"),
                "beats": list(beats), "parts": list(beats),
                "timing": {"intro": intro, "outroAt": t, "total": t + 4.6, "beat": .5},
                "end": {"l1": V["end1"], "l3": V["end3"], "l4": "December: Pro is free until 31 Dec", "l5": "Stats and model projections from NHL game data"}}
        out_dir.mkdir(parents=True, exist_ok=True)
        name = V["name"]
        print(f"desk {series}: {len(beats)} beats, {spec['timing']['total']:.1f}s -> {name}")
        S.render_video(spec, sw, out_dir / name, seed=f"{series}|{date}|{name}", music_file=music, template="desk.html", preview=preview)
    if preview:
        return None
    tags = " ".join(f"#{x}" for x in V["tags"])
    man_p = out_dir / "manifest.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {"date": date, "items": []}
    man["items"] = [i for i in man["items"] if i.get("id") != name]
    rel = lambda q: str(Path(q).resolve().relative_to(S.ROOT)).replace("\\", "/")
    for plat, c in {"youtube": {"title": f"{V['title']} #Shorts"[:100], "tags": V["tags"] + ["evenout"],
                                "description": f"{V['body']}\n\nExplore it free: https://{S.SITE}/{V['link']}?ref=yt\n\n{tags}"},
                    "tiktok": {"caption": f"{V['title']}\n\n{V['body']}\n\nFree on {S.SITE} (link in bio)\n{tags} #hockeytok"}}.items():
        if FORBID.search(json.dumps(c)):
            raise SystemExit(f"betting word in the {plat} caption")
        man["items"].append({"id": name, "series": V["series"], "platform": plat, "file": rel(out_dir / f"{name}.mp4"),
                             "cover": rel(out_dir / f"{name}-cover.jpg"), **c})
    man_p.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
    print("video:", out_dir / f"{name}.mp4")
    return out_dir / f"{name}.mp4"


def plan_for(date: str) -> list:
    """[(series, arg)] the December plan has for the date (series not built yet are left out)."""
    P = json.loads((HERE / "desk_plan.json").read_text(encoding="utf-8"))
    out = []
    if P.get("matchup", {}).get(date):
        out.append(("matchup", P["matchup"][date]))
    b = P.get("slot_b", {}).get(date)
    if b and b.get("series") in ("lens", "lab"):
        out.append((b["series"], b.get("game") or b.get("topic")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(S.ET).date().isoformat())
    ap.add_argument("--series", choices=["matchup", "lens", "lab"], help="one series (default: what the plan has for the date)")
    ap.add_argument("--game", help="AWAY@HOME for matchup / lens")
    ap.add_argument("--topic", help="League Lab topic (desk_plan.json lab_topics)")
    ap.add_argument("--out", default=str(S.ROOT / "video" / "out"))
    ap.add_argument("--music", default=os.environ.get("VIDEO_MUSIC_PATH"))
    ap.add_argument("--pro", default=str(S.ROOT / "output" / "pro" / "latest.json"), help="Pro data json (the app as a Pro user sees it)")
    ap.add_argument("--preview", help="comma-separated times: still frames only")
    a = ap.parse_args()
    day = dt.date.fromisoformat(a.date)
    pro = json.loads(Path(a.pro).read_text(encoding="utf-8")) if a.pro and Path(a.pro).is_file() else None
    mf = a.music if a.music and Path(a.music).is_file() else None
    prev = [float(x) for x in a.preview.split(",")] if a.preview else None
    todo = [(a.series, a.topic if a.series == "lab" else a.game)] if a.series else plan_for(a.date)
    if not todo:
        todo = [("matchup", None)]
    fails = 0
    for series, arg in todo:
        try:
            build(series, day, arg, Path(a.out) / a.date, mf, pro, preview=prev)
        except LookupError as e:      # the plan's game is not on the app (postponed, moved)
            if a.series:
                raise SystemExit(str(e))
            print(f"desk {series}: {e}; using tonight's best instead")
            build(series, day, None, Path(a.out) / a.date, mf, pro, preview=prev)
        except Exception as e:        # noqa: BLE001  one series failing never stops the next
            if a.series:
                raise
            fails += 1
            print(f"::warning::desk {series} failed: {e}")
    if fails == len(todo):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
