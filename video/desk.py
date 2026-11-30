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
  lines    Lines & Pairs: tonight's lines for one game. Both top lines, who moved up, the defence pair to watch.
  cup      Cup Race: Futures (10,000 simulated seasons). East / West playoff picture, Stanley Cup chances, divisions.
  blog     From the Blog: a History post. The blog index, the article, three of its sections.
  pro      Pro Free: the December offer over Pro sections of the app (projection, shot profile, linemates, Futures).

    py -X utf8 video/desk.py --date 2026-12-01                 # everything the plan has for the date
    py -X utf8 video/desk.py --date 2026-12-03 --series lens [--game FLA@TOR]
    py -X utf8 video/desk.py --date 2026-12-04 --series lab --topic vol-F
    py -X utf8 video/desk.py --date 2026-12-05 --long            # Tonight's Slate (Tue, Sat) / Weekly League Report (Sun), 16:9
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
        self.append({"src": f"img/{SEG}{clip['dir']}/", "n": clip["n"], "dur": clip["dur"], "url": clip["url"].replace("https://", ""),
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
        .map(e => ({t: e.textContent.trim(), b: box(e)}))
        .concat([...chart.querySelectorAll('g.exd.tm[data-id]')].map(g => ({t: g.dataset.id, b: box(g)})));   // teams: a logo per team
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
    if m0 and T.get("mode"):             # the presets differ per mode: measure them where they are after the mode click
        lab_setup(pg, {"mode": T["mode"]})
        C._settle(pg, 400)
        m1 = lab_measure(pg, T)
        if m1:
            m0["pre"], m0["pos"] = m1.get("pre"), m1.get("pos")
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
    who = T.get("mode", "players")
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
        abbr = r["meta"].split("·")[0].strip() if r.get("meta") else ""
        lb = next((l for l in m["labels"] if l["t"] == last or l["t"] == r["name"] or l["t"] in r["name"].split() or (who == "teams" and l["t"] == abbr)), None)
        if not lb:
            continue
        lx, ly = C.mid(lb["b"])
        d = 5.4
        cams = [(0, chx, ch["y"] + ch["h"] / 2, 1.0), (.3, chx, ch["y"] + ch["h"] / 2, 1.0), (1.9, lx, ly, 2.0), (d, lx, ly, 2.1)]
        c = C._play(pg, KIND, f"x{2 + used}", d, [(0, ych), (d, ych)], [(1.8, lx - 10, ly + 14, False)], [], {"what": f"explorer label {last}"}, cams=cams)
        vals = r.get("vals") or []
        big = vals[1][1] if len(vals) > 1 else (vals[0][1] if vals else "")
        sub = " · ".join(f"{k.capitalize()} {v}" for k, v in vals[:2])
        head = re.sub(r"\s*\(.*?\)", "", m["head"]).strip().capitalize()
        B.add(c, f"#{r['rank']} · {head}" if head else f"#{r['rank']}", f"{hl(r['name'])}",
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
        B.add(c, "The list", re.sub(r"\s*\(.*?\)", "", m["head"]).strip().capitalize() if m["head"] else "Top of the league",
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


# ------------------------------------------------------------------ Lines & Pairs
LN_KEYS = ["f1", "f2", "f3", "f4", "d1", "d2", "d3", "pp1", "pp2"]


def lines_read(pg, gid: str) -> list:
    """Every line / pair card on the Lines tab: key, side (0 away, 1 home), names, pills, xG%, minutes text."""
    pg.evaluate("(gid) => { go({tab: 'games', game: gid}); state.side = 'lines'; render(); gamePage(); }", gid)
    pg.wait_for_timeout(1200)
    rows = pg.evaluate("""() => [...document.querySelectorAll('#sidebody .lnrow')].map(r => [...r.querySelectorAll('.lncard')].map(c => c.innerText.split('\\n').map(s => s.trim()).filter(Boolean)))""")
    out = []
    for i, cards in enumerate(rows[:len(LN_KEYS)]):
        for side, lines in enumerate(cards[:2]):
            names, pills = [], []
            for ln in lines:
                m = re.match(r"^([A-Z]\.(?: ?[A-Z]\.)? [A-Za-z'\-. ]+?) ([LCRD])\b(.*)$", ln)
                if m:
                    names.append(m.group(1))
                    rest = m.group(3).strip()
                    if rest:
                        pills.append((m.group(1), rest))
            txt = " | ".join(lines)
            xg = re.search(r"xG% (\d+)%", txt)
            mins = re.search(r"Together at 5-on-5: ([^|]+)", txt)
            ppl = re.search(r"PP this season[^:]*: ([^|]+)", txt)
            out.append({"key": LN_KEYS[i], "side": side, "names": names, "pills": pills, "xg": int(xg.group(1)) if xg else None,
                        "mins": mins.group(1).strip() if mins else "", "small": "Small sample" in txt or "New combo" in txt,
                        "pp": ppl.group(1).strip() if ppl else ""})
    return out


def lines(C, pg, date: str, want: str | None) -> dict | None:
    gid = pick_game(pg, date, want)
    if not gid:
        if want:
            raise LookupError(f"no game {want} on {date}")
        return None
    F = game_facts(pg, gid)
    A, H = F["away"], F["home"]
    an, hn = nick(F["away_name"]), nick(F["home_name"])
    cards = lines_read(pg, gid)
    if not cards:
        print(f"desk lines: no lines for {A} @ {H}")
        return None
    print(f"desk lines: {A} @ {H}, {len(cards)} cards")
    team = lambda c: (A, an) if c["side"] == 0 else (H, hn)
    short = lambda c: " – ".join(n.split(". ", 1)[-1] for n in c["names"])
    B = Beats()
    used = set()

    def shoot(c, kick, title, call):
        tm, _ = team(c)
        B.add(C.game(gid, "lines", kind=KIND, name=f"n{len(B) + 1}", focus=(tm, c["key"]), dur=6.0, on_tab=bool(B)), kick, title, call)
        used.add((c["key"], c["side"]))

    # 1-2 both top lines
    for side in (0, 1):
        c = next((x for x in cards if x["key"] == "f1" and x["side"] == side), None)
        if c and c["names"]:
            tm, nk = team(c)
            shoot(c, f"{tm} · line 1", f"The {hl(nk)} top line",
                  {"big": f"{c['xg']}%" if c["xg"] is not None else "New", "count": c["xg"] is not None,
                   "lab": short(c), "sub": f"Expected-goals share together · {c['mins']}" if c["mins"] else "Together for the first time",
                   "color": S.team_color(tm)})
    # 3 who moved: a promotion / more ice time
    mv = next(((x, n, p) for x in cards for n, p in x["pills"] if x["key"] in ("f1", "f2", "f3", "d1", "d2") and re.search(r"Promoted|▲", p)
               and (x["key"], x["side"]) not in used), None)
    if mv:
        c, n, p = mv
        tm, nk = team(c)
        toi = re.search(r"TOI ([+−-][\d.]+)", p)
        where = "the top pair" if c["key"] == "d1" else ("pair " + c["key"][1] if c["key"].startswith("d") else "line " + c["key"][1])
        shoot(c, f"{tm} · lineup change", f"{hl(n.split('. ', 1)[-1])} moves up",
              {"big": f"{toi.group(1)} min" if toi else "Up", "count": False,
               "lab": f"{n}: {'more ice time lately' if toi else 'promoted to ' + where}",
               "sub": f"Now with {', '.join(x.split('. ', 1)[-1] for x in c['names'] if x != n)}", "color": S.team_color(tm)})
    # 4 the pair with the best expected-goals share (a real sample)
    pairs = [x for x in cards if x["key"] in ("d1", "d2", "d3") and x["xg"] is not None and not x["small"] and (x["key"], x["side"]) not in used]
    if pairs:
        c = max(pairs, key=lambda x: x["xg"])
        tm, nk = team(c)
        shoot(c, f"{tm} · defence", f"The pair to watch: {hl(short(c))}",
              {"big": f"{c['xg']}%", "lab": "Expected-goals share together at 5-on-5", "sub": c["mins"], "color": S.team_color(tm)})
    pp = [x for x in cards if x["key"] == "pp1" and x["names"]]
    if pp:
        pts = lambda x: sum(int(n) for n in re.findall(r"(\d+) [GA]\b", x.get("pp", "") or ""))
        c = max(pp, key=pts)
        tm, nk = team(c)
        m = re.search(r"(\d+) G · (\d+) A", c.get("pp", ""))
        shoot(c, f"{tm} · power play", f"The {hl(nk)} first power-play unit",
              {"big": f"{int(m.group(1)) + int(m.group(2))} pts" if m else "PP1", "count": False,
               "lab": short(c), "sub": f"Power play this season, these five: {m.group(1)} goals · {m.group(2)} assists" if m else "",
               "color": S.team_color(tm)})
    start = F.get("start") or f"{date}T23:00:00Z"
    day = dt.date.fromisoformat(date)
    return {"series": "lines", "badge": "Lines & Pairs", "beats": B, "name": f"lines-{date}-{A.lower()}-{H.lower()}",
            "day": f"{S.short_day(day)} · {et_time(start)}", "meta": f"{S.short_day(day)} · {et_time(start)} · {F.get('venue') or ''}".strip(" ·"),
            "hook": "Tonight's lines and pairs:<br><b>who plays with whom?</b>",
            "away": {"abbr": A, "name": F["away_name"], "logo": F["logo_a"], "color": S.team_color(A)},
            "home": {"abbr": H, "name": F["home_name"], "logo": F["logo_h"], "color": S.team_color(H)},
            "end1": "Every line. Every pair.", "end3": "Tonight's lines for every game, and how they do together: free on evenout.app",
            "title": f"{F['away_name']} vs {F['home_name']}: tonight's lines and pairs", "link": f"app/game/{gid}",
            "body": f"{F['away_name']} at {F['home_name']}: both top lines, who moved up, and the defence pair to watch, with how each combination does together at 5-on-5.",
            "tags": ["NHL", "hockey", "NHLstats", "NHLlines", an.replace(" ", ""), hn.replace(" ", "")]}


# ------------------------------------------------------------------ Cup Race (Futures, 10,000 simulated seasons)
CUP_TOPICS = {
    "east": {"f": "East", "kick": "Cup Race · East", "hook_title": "The East", "hook_sub": "Playoff chances", "hook": "Who makes the playoffs <b>in the East?</b>",
             "title": "The East playoff picture: who is in, who is on the bubble"},
    "west": {"f": "West", "kick": "Cup Race · West", "hook_title": "The West", "hook_sub": "Playoff chances", "hook": "Who makes the playoffs <b>in the West?</b>",
             "title": "The West playoff picture: who is in, who is on the bubble"},
    "cup": {"f": "all", "kick": "Cup Race", "hook_title": "The Stanley Cup", "hook_sub": "Chances for all 32 teams", "hook": "Who actually <b>wins the Cup?</b>",
            "title": "Stanley Cup chances for every NHL team"},
    "div": {"f": "all", "kick": "Cup Race · divisions", "hook_title": "Four divisions", "hook_sub": "Who wins each one", "hook": "The division races <b>right now</b>",
            "title": "NHL division races: who wins each division"},
}


def fu_rows(pg) -> list:
    return pg.evaluate("""() => { const F = DATA.futures?.teams || {}; return Object.entries(F).map(([t, x]) => ({t, po: x.playoffs, cup: x.cup, fin: x.final, cf: x.cf, div: x.div,
        divn: x.div_name, conf: x.conf, pts: x.pts, now: x.pts_now, gp: x.gp})); }""")


def fu_clip(C, pg, name: str, fuf: str, fus: str, light: list, click: str | None, dur: float = 6.0, start=("all", "cup")):
    """Futures teams table: a click on a filter (#fuf) or a column (th[data-fs]) puts it in (fuf, fus); then the teams in
    `light` light up one after another and the camera frames them."""
    K = __import__("appclips").KINDS[KIND]
    C._mode(pg, None)

    def setv(f, s):
        pg.evaluate("([f, s]) => { state.fuv = 'teams'; state.fuf = f; state.fus = s; go({tab: 'futures'}); futuresTab(); }", [f, s])
    setv(fuf, fus)
    C._settle(pg, 600)
    rows = pg.evaluate("""(ts) => ts.map(t => { const r = [...document.querySelectorAll('.futab tbody tr')].find(tr => (tr.querySelector('b.show-xs')?.textContent || '').trim() === t);
        return r ? __clip.box(r) : null; })""", light)
    tbl = pg.evaluate("() => __clip.box('.futab')")
    setv(*start)
    C._settle(pg, 400)
    btn = None
    if click == "filter":
        btn = pg.evaluate("(f) => { const b = document.querySelector(`#fuf [data-f=\"${f}\"]`); return b ? __clip.box(b) : null; }", fuf)
    elif click == "sort":
        btn = pg.evaluate("(s) => { const b = document.querySelector(`th[data-fs=\"${s}\"]`); return b ? __clip.box(b) : null; }", fus)
    rows = [r for r in rows if r]
    if not rows or not tbl:
        print(f"  futures clip {name}: rows not found {light}")
        return None
    lo, hi = min(r["y"] for r in rows), max(r["y"] + r["h"] for r in rows)
    y1 = max(0.0, (lo + hi) / 2 - K["vh"] / 2)
    t_tap = 1.1 if btn else .2
    y0 = max(0.0, btn["y"] - K["vh"] * .3) if btn else y1
    keys = [(0, y0), (t_tap + .4, y0), (t_tap + 1.5, y1), (dur, y1)]
    events, acts, cams = [], [], []
    apply = f"state.fuf = {json.dumps(fuf)}; state.fus = {json.dumps(fus)}; futuresTab();"
    if btn:
        bx, by = C.mid(btn)
        events.append((t_tap, bx, by, True))
        acts.append((t_tap, f"() => {{ {apply} window.scrollTo(0, {int(y0)}); }}"))
        cams += [(0, bx, by, 1.0), (t_tap - .45, bx, by, 1.5), (t_tap + .4, bx, by, 1.5)]
    else:
        acts.append((.05, f"() => {{ {apply} window.scrollTo(0, {int(y1)}); }}"))
    hlj = """(ts) => ts.forEach((t, j) => [...document.querySelectorAll('.futab tbody tr')].forEach(tr => {
             if ((tr.querySelector('b.show-xs')?.textContent || '').trim() === t) tr.classList.add(j ? '__hl2' : '__hl'); }))"""
    for j, r in enumerate(rows):
        th = t_tap + 1.7 + j * .6
        events.append((th, r["x"] + min(r["w"] * .3, 300), r["y"] + r["h"] / 2, False))
        acts.append((th, f"() => ({hlj})({json.dumps(light[:j + 1])})"))
    box = {"x": tbl["x"], "y": lo - 30, "w": min(tbl["w"], 1000), "h": hi - lo + 60}
    fx, fy = C.mid(box)
    z = max(1.2, C.fit(box, KIND, pad=20, zmax=1.7))
    if not btn:
        cams += [(0, fx, fy, 1.0)]
    cams += [(t_tap + 1.6, fx, fy, z), (dur, fx, fy, z)]
    return C._play(pg, KIND, name, dur, keys, events, acts, {"what": f"futures {fuf}/{fus}: {light}", "page": "futures"}, cams=cams)


def cup(C, pg, date: str, topic: str | None) -> dict | None:
    topic = topic or "cup"
    T = CUP_TOPICS[topic]
    R = [r for r in fu_rows(pg) if r.get("po") is not None]
    if not R:
        print("desk cup: no futures")
        return None
    names = pg.evaluate("() => Object.fromEntries(DATA.games.flatMap(g => [[g.home, g.home_name], [g.away, g.away_name]]))")
    nm = lambda t: names.get(t) or t
    P = lambda x: ">99%" if (x or 0) >= .995 else ("<1%" if (x or 0) < .005 else f"{round((x or 0) * 100)}%")
    B = Beats()
    if topic in ("east", "west"):
        conf = sorted([r for r in R if r["conf"] == T["f"]], key=lambda r: -r["po"])
        top = conf[0]
        B.add(fu_clip(C, pg, "c1", T["f"], "playoffs", [top["t"]], "filter"), T["kick"], f"The {hl(T['f'])}: the team to beat",
              {"big": P(top["po"]), "lab": f"{top['t']}: chance to make the playoffs", "sub": f"{P(top['cup'])} to win the Cup · projected {round(top['pts'])} points",
               "color": S.team_color(top["t"])})
        bub = sorted(sorted(conf, key=lambda r: abs(r["po"] - .5))[:2], key=lambda r: -r["po"])
        B.add(fu_clip(C, pg, "c2", T["f"], "playoffs", [b["t"] for b in bub], None), "On the bubble", f"{hl(bub[0]['t'])} or {hl(bub[1]['t'])}?",
              {"big": f"{P(bub[0]['po'])} / {P(bub[1]['po'])}", "count": False, "lab": "Chance to make the playoffs",
               "sub": f"{bub[0]['t']} {bub[0]['now']} pts in {bub[0]['gp']} GP · {bub[1]['t']} {bub[1]['now']} pts in {bub[1]['gp']} GP", "color": S.team_color(bub[0]["t"])})
        cf = sorted(conf, key=lambda r: -(r.get("cf") or 0))[:2]
        top3 = sorted(conf, key=lambda r: -r["cup"])[:3]
        B.add(fu_clip(C, pg, "c3", T["f"], "cup", [r["t"] for r in top3], "sort", start=(T["f"], "playoffs")), "Win the Cup", f"The {hl(T['f'])}'s real contenders",
              {"big": P(top3[0]["cup"]), "lab": f"{top3[0]['t']}: chance to win the Stanley Cup", "sub": " · ".join(f"{r['t']} {P(r['cup'])}" for r in top3),
               "color": S.team_color(top3[0]["t"])})
        B.add(fu_clip(C, pg, "c4", T["f"], "cf", [r["t"] for r in cf], "sort", start=(T["f"], "cup")), "Conference final", f"The likeliest {hl(T['f'])} final",
              {"big": f"{cf[0]['t']} – {cf[1]['t']}", "count": False, "lab": "Most likely to reach the conference final",
               "sub": f"{cf[0]['t']} {P(cf[0]['cf'])} · {cf[1]['t']} {P(cf[1]['cf'])}", "color": S.team_color(cf[0]["t"])})
    elif topic == "cup":
        top = sorted(R, key=lambda r: -r["cup"])
        B.add(fu_clip(C, pg, "c1", "all", "cup", [top[0]["t"]], "sort", start=("all", "playoffs")), T["kick"], f"The favourite: {hl(nick(nm(top[0]['t'])))}",
              {"big": P(top[0]["cup"]), "lab": f"{nm(top[0]['t'])}: chance to win the Cup", "sub": f"{P(top[0]['fin'])} to reach the final", "color": S.team_color(top[0]["t"])})
        B.add(fu_clip(C, pg, "c2", "all", "cup", [r["t"] for r in top[1:4]], None), "The chasers", "Three teams *right* *behind*",
              {"big": P(top[1]["cup"]), "lab": " · ".join(f"{r['t']} {P(r['cup'])}" for r in top[1:4]), "sub": "Chance to win the Cup, from 10,000 simulated seasons",
               "color": S.team_color(top[1]["t"])})
        fin = sorted(R, key=lambda r: -r["fin"])[:2]
        B.add(fu_clip(C, pg, "c3", "all", "final", [r["t"] for r in fin], "sort"), "The final", "The most likely *Cup* *final*",
              {"big": f"{fin[0]['t']} – {fin[1]['t']}", "count": False, "lab": "The two teams most likely to reach the final",
               "sub": f"{fin[0]['t']} {P(fin[0]['fin'])} · {fin[1]['t']} {P(fin[1]['fin'])}", "color": S.team_color(fin[0]["t"])})
    else:   # divisions: each division's leader
        leads = [max((r for r in R if r["divn"] == d), key=lambda r: r["div"] or 0) for d in sorted({r["divn"] for r in R if r.get("divn")})]
        leads.sort(key=lambda r: -(r["div"] or 0))
        B.add(fu_clip(C, pg, "c1", "all", "div", [leads[0]["t"]], "sort"), T["kick"], f"The safest lead: {hl(nick(nm(leads[0]['t'])))}",
              {"big": P(leads[0]["div"]), "lab": f"{leads[0]['t']}: chance to win the {leads[0]['divn']}", "sub": f"Projected {round(leads[0]['pts'])} points",
               "color": S.team_color(leads[0]["t"])})
        B.add(fu_clip(C, pg, "c2", "all", "div", [r["t"] for r in leads[1:]], None), "The other three", "Every *division* *leader*",
              {"big": P(leads[-1]["div"]), "lab": " · ".join(f"{r['t']} {P(r['div'])}" for r in leads[1:]), "sub": "Chance to win the division",
               "color": S.team_color(leads[1]["t"])})
        close = leads[-1]
        pair = sorted((x for x in R if x["divn"] == close["divn"]), key=lambda r: -(r["div"] or 0))[:2]
        B.add(fu_clip(C, pg, "c3", close["divn"], "div", [r["t"] for r in pair], "filter"), f"The {close['divn']}", f"The closest race: the {hl(close['divn'])}",
              {"big": f"{P(pair[0]['div'])} / {P(pair[1]['div'])}", "count": False, "lab": f"{pair[0]['t']} vs {pair[1]['t']}", "sub": "Chance to win the division",
               "color": S.team_color(close["t"])})
    day = dt.date.fromisoformat(date)
    return {"series": "cup", "badge": "Cup Race", "beats": B, "name": f"cup-{date}-{topic}", "day": S.short_day(day),
            "subject": {"logo": "", "title": T["hook_title"], "sub": T["hook_sub"], "color": "#b794ff"}, "hook": T["hook"],
            "end1": "Every team. Every chance.", "end3": "Playoff and Stanley Cup chances for all 32 teams: free on evenout.app",
            "title": T["title"], "link": "app/futures",
            "body": f"{T['title']}, from 10,000 simulated seasons: the rest of the schedule is played out from today's standings and each team's strength, then the playoffs.",
            "tags": ["NHL", "hockey", "NHLstats", "StanleyCup", "NHLplayoffs"]}


# ------------------------------------------------------------------ From the Blog (History posts)
def doc_page(C, path: str):
    """A page of the site that is not the app (the blog), in the desk browser: same size, overlay and guard."""
    from appclips import KINDS, DRIVER, HOST
    K = KINDS[KIND]
    ctx = C.br.new_context(viewport={"width": K["vw"], "height": K["vh"]}, device_scale_factor=K["dpr"], locale="en-US",
                           timezone_id="America/New_York", color_scheme="dark")
    ctx.add_init_script("try{localStorage.setItem('set:theme','dark')}catch(e){}")
    ctx.route("**/*", C.site.handle)
    pg = ctx.new_page()
    pg.goto(HOST + path)
    pg.wait_for_load_state("load")
    pg.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
    pg.evaluate(DRIVER)
    pg.evaluate("() => { __clip.setKind(false); document.body.classList.add('__desk'); }")
    C._settle(pg, 800)
    return pg


def blog(C, pg_app, date: str, slug: str | None) -> dict | None:
    if not slug:
        raise SystemExit("From the Blog needs a post slug")
    meta = json.loads((S.ROOT / "blog" / "posts" / f"{slug}.json").read_text(encoding="utf-8"))
    if meta.get("section") != "history":
        raise SystemExit(f"{slug} is not a History post (Betting Lab posts are never filmed)")
    B = Beats()
    # 1 the blog index: the post's card lights up, the cursor goes to it
    ix = doc_page(C, "blog/index.html")
    ix.evaluate("() => { const b = [...document.querySelectorAll('button')].find(b => /^history$/i.test(b.textContent.trim())); if (b) b.click(); window.scrollTo(0, 0); }")
    C._settle(ix, 500)                   # History only: the Betting Lab posts are never in the picture
    card = ix.evaluate("""(slug) => { const a = [...document.querySelectorAll('a')].find(a => (a.getAttribute('href') || '').includes(slug));
        const c = a && (a.closest('article, .card, li') || a); if (!c) return null; c.dataset.__f = '1'; return __clip.box(c); }""", slug)
    if card:
        cx, cy = C.mid(card)
        K = __import__("appclips").KINDS[KIND]
        y = max(0.0, card["y"] - K["vh"] * .35)
        acts = [(1.6, "() => { const c = document.querySelector('[data-__f]'); if (c) c.classList.add('__hl'); }")]
        c = C._play(ix, KIND, "g1", 5.0, [(0, 0), (.4, 0), (1.4, y), (5.0, y)], [(1.8, cx, cy, False)], acts,
                    {"what": f"blog index: {slug}", "page": "blog"}, cams=[(0, cx, cy, 1.0), (1.4, cx, cy, 1.0), (2.6, cx, cy, C.fit(card, KIND, pad=60, zmax=1.8))])
        B.add(c, "From the evenout blog", "Hockey history, *told* *properly*",
              {"big": f"{meta.get('read_min', 5)} min", "count": False, "lab": meta["title"].split(":")[0], "sub": "A History story on the evenout blog", "color": "#b794ff"})
    ix.context.close()
    # 2 the article: title and photo; 3-5 three sections, each heading framed with its opening lines
    ar = doc_page(C, f"blog/{slug}.html")
    m = ar.evaluate("""() => { const h1 = document.querySelector('h1'); const hero = document.querySelector('.hero, figure, header img');
        const secs = [...document.querySelectorAll('article h2, main h2, h2')].map(h => { const p = h.nextElementSibling;
          let txt = ''; let e = p; while (e && !/^H2$/.test(e.tagName) && txt.length < 400) { if (/^(P|BLOCKQUOTE)$/.test(e.tagName)) txt += ' ' + e.innerText; e = e.nextElementSibling; }
          const r = h.getBoundingClientRect(), pr = p ? p.getBoundingClientRect() : r;
          return {h: h.innerText.trim(), txt: txt.trim(), box: {x: Math.min(r.left, pr.left), y: r.top + scrollY, w: Math.max(r.width, pr.width), h: (pr.bottom - r.top)}}; });
        return {title: h1 ? __clip.box(h1) : null, hero: hero ? __clip.box(hero) : null, secs}; }""")
    K = __import__("appclips").KINDS[KIND]
    if m and m["title"]:
        tb = m["title"]
        hb = m["hero"] or tb
        tx, ty = C.mid(tb)
        y1 = max(0.0, (hb["y"] + hb["h"] / 2) - K["vh"] / 2) if m["hero"] else 0.0
        c = C._play(ar, KIND, "g2", 6.0, [(0, 0), (2.6, 0), (5.0, min(y1, 260)), (6.0, min(y1, 260))], [], [],
                    {"what": f"blog post {slug}: title", "page": f"blog/{slug}"},
                    cams=[(0, tx, ty, 1.0), (.3, tx, ty, 1.0), (2.2, tx, ty, C.fit(tb, KIND, pad=50, zmax=1.7)), (6.0, tx, ty + 80, 1.15)])
        deck = meta.get("deck", "")
        when = re.match(r"^([A-Z][a-z]+ \d{1,2}, \d{4})", deck)
        B.add(c, "From the blog", meta["title"].split(":")[0],
              {"big": when.group(1).split(", ")[1] if when else "", "count": False, "lab": when.group(1) if when else "", "sub": meta["title"].split(":", 1)[-1].strip(),
               "color": "#b794ff"})
    secs = [s for s in (m or {}).get("secs", []) if s["txt"] and not FORBID.search(s["h"] + " " + re.split(r"(?<=[.!?])\s", s["txt"])[0])][:5]
    pick = secs[:1] + secs[2:3] + secs[-1:] if len(secs) >= 4 else secs[:3]
    for i, s in enumerate(pick):
        b = s["box"]
        y = max(0.0, b["y"] - 120)
        bx, by = C.mid({"x": b["x"], "y": b["y"], "w": b["w"], "h": min(b["h"], 300)})
        z = C.fit({"x": b["x"], "y": b["y"], "w": b["w"], "h": min(b["h"], 300)}, KIND, pad=40, zmax=1.8)
        c = C._play(ar, KIND, f"g{3 + i}", 6.0, [(0, max(0.0, y - 260)), (1.3, y), (6.0, y + 70)], [], [],
                    {"what": f"blog post {slug}: {s['h']}", "page": f"blog/{slug}"}, cams=[(0, bx, by, 1.0), (1.3, bx, by, 1.0), (2.4, bx, by, z), (6.0, bx, by + 70, z * 1.03)])
        first = re.split(r"(?<=[a-z0-9)\"'”][.!?])\s", s["txt"])[0]      # not after an initial ("Charles F. Adams")
        num = re.search(r"\b(1[89]\d\d|20[0-2]\d)\b", first)              # a year from that sentence, else none
        B.add(c, f"Part {i + 1}", s["h"], {"big": num.group(1) if num else "", "count": False, "lab": first[:110] + ("…" if len(first) > 110 else ""),
                                          "sub": "", "color": "#b794ff"})
    ar.context.close()
    day = dt.date.fromisoformat(date)
    credit = re.sub(r"<[^>]+>", "", meta.get("hero", {}).get("credit", ""))
    short_t = meta["title"].split(":")[0]
    return {"series": "blog", "badge": "From the Blog", "beats": B, "name": f"blog-{date}-{slug}", "day": S.short_day(day),
            "subject": {"logo": "", "title": short_t, "sub": (re.match(r"^([A-Z][a-z]+ \d{1,2}, \d{4})", meta.get("deck", "")) or [None, "From the evenout blog"])[1],
                        "color": "#b794ff"},
            "hook": f"<b>{meta['title'].split(':', 1)[-1].strip()}</b>",
            "end1": "Read the whole story.", "end3": "Hockey history on the evenout blog: free at evenout.app/blog",
            "title": meta["title"], "link": f"blog/{slug}",
            "body": f"{meta.get('deck', '')}\n\nPhoto: {credit}" if credit else meta.get("deck", ""),
            "tags": ["NHL", "hockey", "hockeyhistory", "NHLhistory"]}


# ------------------------------------------------------------------ Pro Free (December promo, the desktop app)
PRO_DAYS = {
    "2026-12-13": ("Everything in evenout Pro", "Free until 31 December", "Every Pro feature. <b>Free until 31 December.</b>"),
    "2026-12-25": ("A gift for December", "Pro is free until 31 Dec", "Pro is free <b>until 31 December</b>"),
    "2026-12-29": ("3 days left", "Pro is free until 31 Dec", "3 days left: <b>Pro is free</b>"),
    "2026-12-31": ("Last day", "Pro is free until midnight ET", "Last day: <b>Pro is free until midnight</b>"),
}


def pro_free(C, pg, date: str, _arg=None) -> dict | None:
    t1, t2, hook = PRO_DAYS.get(date, ("evenout Pro", "Free until 31 December", "Every Pro feature. <b>Free until 31 December.</b>"))
    B = Beats()
    sub = "Pro · free until 31 December · no card"
    cands = lens_pick(pg, date, None)
    p = None
    for c in cands[:5]:
        clip = safe_card(C, c, "proj", "p1", c.get("game"), 5.0)
        if clip:
            p = c
            B.add(clip, "Pro · season projections", f"Where every season *ends* *up*",
                  {"big": "Free", "count": False, "lab": f"{c['name']}: {c.get('proj') or round(c['pace'])} points projected, with milestone chances", "sub": sub, "color": "#ff4fa8"})
            break
    if p:
        B.add(safe_card(C, p, "shots", "p2", p.get("game"), 5.0), "Pro · shot profiles", "How every player *gets* his *chances*",
              {"big": "Free", "count": False, "lab": "Volume, location and danger, ranked against the league", "sub": sub, "color": "#ff4fa8"})
        B.add(safe_card(C, p, "luck", "p3", p.get("game"), 5.0), "Pro · skill or luck", "Is the streak *real*?",
              {"big": "Free", "count": False, "lab": "Shooting % against true talent, for every player", "sub": sub, "color": "#ff4fa8"})
    R = sorted([r for r in fu_rows(pg) if r.get("cup") is not None], key=lambda r: -r["cup"])[:3]
    if R:
        B.add(fu_clip(C, pg, "p4", "all", "cup", [r["t"] for r in R], "sort", dur=5.0, start=("all", "playoffs")), "Futures", "Every team's *Cup* *chances*",
              {"big": "Free", "count": False, "lab": "10,000 simulated seasons: playoffs, every round, the Cup", "sub": "Free for everyone, all season", "color": "#b794ff"})
    day = dt.date.fromisoformat(date)
    return {"series": "pro", "badge": "December", "beats": B, "name": f"pro-{date}", "day": S.short_day(day),
            "subject": {"logo": "", "title": t1, "sub": t2, "color": "#ff4fa8"}, "hook": hook,
            "end1": "Sign up free.", "end3": "Every Pro feature until 31 December. Free account, no card, nothing to cancel.",
            "title": f"December: evenout Pro is free ({t1.lower()})" if date in PRO_DAYS and date != "2026-12-13" else "December: evenout Pro is free",
            "link": "app",
            "body": ("Every Pro feature on evenout, free for everyone until 31 December: season projections, shot profiles, skill or luck and more. "
                     "Create a free account. No card, no payment, nothing to cancel: on 1 January your account simply goes back to Free."),
            "tags": ["NHL", "hockey", "NHLstats", "December"]}


# ------------------------------------------------------------------ long videos (16:9, YouTube only): Tonight's Slate, Weekly League Report
SEG = ""          # clip folder of the segment being recorded (long videos record many segments into one img/ tree)


def ranked_games(pg, date: str) -> list:
    """Tonight's games, best matchup first (both teams likely in the playoffs, closest win chance)."""
    return pg.evaluate("""(day) => { const up = g => !g.state || ['FUT','PRE'].includes(g.state);
      const po = t => DATA.futures?.teams?.[t]?.playoffs ?? .5;
      const sc = g => Math.min(po(g.away), po(g.home)) * (1 - Math.abs((g.default?.p_home ?? .5) - (g.default?.p_away ?? .5)));
      return DATA.games.filter(g => up(g) && g.date === day).sort((a, b) => sc(b) - sc(a))
        .map(g => ({id: String(g.id), a: g.away, h: g.home, an: g.away_name, hn: g.home_name, start: g.start, la: DATA.logos?.[g.away]?.dark || '', lh: DATA.logos?.[g.home]?.dark || ''})); }""", date)


def segment(C, root: Path, k: int, fn, *args) -> list:
    """Record one segment's beats into img/s<k>/; a segment that fails is left out (the video goes on without it)."""
    global SEG
    SEG = f"s{k}/"
    C.work = root / "img" / f"s{k}"
    C.work.mkdir(parents=True, exist_ok=True)
    try:
        V = fn(*args)
        return list(V["beats"]) if V else []
    except Exception as e:  # noqa: BLE001
        print(f"::warning::long video segment {k} ({getattr(fn, '__name__', fn)}) failed: {str(e).splitlines()[0][:160]}")
        return []
    finally:
        SEG = ""


def chapter(num: str, title: str, sub: str = "", label: str | None = None, la: str = "", lh: str = "") -> dict:
    return {"kind": "chapter", "num": num, "title": title, "sub": sub, "label": label or title, "la": la, "lh": lh}


def long_slate(C, root: Path, pg, date: str, n: int = 5) -> dict | None:
    plan = json.loads((HERE / "desk_plan.json").read_text(encoding="utf-8")).get("matchup", {}).get(date)
    gs = ranked_games(pg, date)
    if plan:
        gs.sort(key=lambda g: 0 if f"{g['a']}@{g['h']}" == plan else 1)
    gs = gs[:n]
    if len(gs) < 2:
        print(f"desk long: {len(gs)} games on {date}, no slate video")
        return None
    beats, k = [], 0
    for j, g in enumerate(gs):
        bs = segment(C, root, k, matchup, C, pg, date, f"{g['a']}@{g['h']}")
        k += 1
        if bs:
            beats.append(chapter(f"Game {j + 1} of {len(gs)}", f"{g['a']} @ {g['h']}", f"{g['an']} at {g['hn']} · {et_time(g['start'])}",
                                 f"{g['a']} @ {g['h']}", g["la"], g["lh"]))
            beats += bs
    bs = segment(C, root, k, lens, C, pg, date, None)
    k += 1
    if bs:
        beats.append(chapter("Player to watch", "One player, up close", "Projection, shot profile, skill or luck, every game", "Player to watch"))
        beats += bs
    bs = segment(C, root, k, cup, C, pg, date, "cup")
    if bs:
        beats.append(chapter("The big picture", "The Stanley Cup race", "10,000 simulated seasons, all 32 teams", "The Cup race"))
        beats += bs
    day = dt.date.fromisoformat(date)
    games = [{"a": g["a"], "h": g["h"], "la": g["la"], "lh": g["lh"]} for g in gs]
    return {"name": f"long-slate-{date}", "badge": "Tonight's Slate", "day": S.short_day(day), "beats": beats,
            "hook": {"kick": f"{S.short_day(day)} · before puck drop", "title": "Tonight's Slate", "sub": f"{len(gs)} games, analysed on evenout", "games": games},
            "end": {"l1": "Make your own read.", "l3": "Every game, every line, every player: free on evenout.app",
                    "l4": "December: Pro is free until 31 Dec", "l5": "Stats and model projections from NHL game data"},
            "title": f"NHL tonight ({day.strftime('%b')} {day.day}): {', '.join(g['a'] + ' @ ' + g['h'] for g in gs[:3])} and more, analysed",
            "body": (f"Tonight's NHL games, analysed before puck drop on evenout: projected score and win chance, where each game is won, "
                     f"both goalies and the players to watch, then one player up close and the Stanley Cup race."),
            "tags": ["NHL", "hockey", "NHLstats", "NHLtonight", "NHLanalytics"] + [nick(g["an"]).replace(" ", "") for g in gs[:3]]}


def long_report(C, root: Path, pg, date: str) -> dict | None:
    beats, k = [], 0
    for fn, arg, num, title, sub in [
        (cup, "cup", "Chapter 1", "The Stanley Cup race", "10,000 simulated seasons"),
        (cup, "east", "Chapter 2", "The East", "Who is in, who is on the bubble"),
        (cup, "west", "Chapter 3", "The West", "Who is in, who is on the bubble"),
        (lab, "teams-luck", "Chapter 4", "Lucky or real?", "All 32 teams: goals against expected goals"),
        (lab, "luck-F", "Chapter 5", "Forwards", "Who is running hot, who is unlucky"),
        (lab, "s60-D", "Chapter 6", "Defencemen", "Who drives the shots"),
    ]:
        bs = segment(C, root, k, fn, C, pg, date, arg)
        k += 1
        if bs:
            beats.append(chapter(num, title, sub, title))
            beats += bs
    # the week ahead: the plan's headline games for the next days, the projection of each
    plan = json.loads((HERE / "desk_plan.json").read_text(encoding="utf-8")).get("matchup", {})
    d0 = dt.date.fromisoformat(date)
    ahead = [(d.isoformat(), plan[d.isoformat()]) for d in (d0 + dt.timedelta(days=i) for i in range(1, 8)) if d.isoformat() in plan][:3]
    wk = []
    global SEG
    for j, (d, gm) in enumerate(ahead):
        SEG = f"s{k}/"
        C.work = root / "img" / f"s{k}"
        C.work.mkdir(parents=True, exist_ok=True)
        try:
            gid = pick_game(pg, d, gm)
            if gid:
                F = game_facts(pg, gid)
                B = Beats()
                fav = F["away"] if (F["p_away"] or 0) >= (F["p_home"] or 0) else F["home"]
                dd = dt.date.fromisoformat(d)
                B.add(hero_clip(C, gid, "w", 5.6), f"{dd.strftime('%A')} · the week ahead", f"{hl(nick(F['away_name']))} at {hl(nick(F['home_name']))}",
                      {"big": f"{F['proj_a']:.2f} – {F['proj_h']:.2f}", "lab": "Projected goals", "sub": f"Win chance: {F['away']} {pct(F['p_away'])} · {F['home']} {pct(F['p_home'])}",
                       "color": S.team_color(fav)})
                wk += list(B)
        except Exception as e:  # noqa: BLE001
            print(f"  week ahead {gm}: {str(e).splitlines()[0][:120]}")
        k += 1
    SEG = ""
    if wk:
        beats.append(chapter("Chapter 7", "The week ahead", "The games to watch, projected", "The week ahead"))
        beats += wk
    day = dt.date.fromisoformat(date)
    return {"name": f"long-report-{date}", "badge": "Weekly League Report", "day": S.short_day(day), "beats": beats,
            "hook": {"kick": f"Week ending {S.short_day(day)}", "title": "The League Report", "sub": "The Cup race, every team, every player: on evenout", "games": []},
            "end": {"l1": "Build your own read.", "l3": "Every chart, every team, every player: free on evenout.app",
                    "l4": "December: Pro is free until 31 Dec", "l5": "Stats and model projections from NHL game data"},
            "title": f"NHL weekly report ({day.strftime('%b')} {day.day}): the Cup race, lucky teams, hot and cold players",
            "body": ("This week in the NHL on evenout: Stanley Cup and playoff chances from 10,000 simulated seasons, the East and West races, "
                     "which teams are lucky and which are real, the forwards running hot or cold, the defencemen who drive the shots, and the week ahead."),
            "tags": ["NHL", "hockey", "NHLstats", "NHLanalytics", "StanleyCup"]}


def build_long(kind: str, day: dt.date, out_dir: Path, pro_data: dict | None) -> Path | None:
    """kind: slate (Tue / Sat) or report (Sun). YouTube only, original music (never the licensed song)."""
    from appclips import AppClips
    date = day.isoformat()
    with tempfile.TemporaryDirectory() as td:
        sw = Path(td) / "long"
        (sw / "img").mkdir(parents=True)
        C = AppClips(sw / "img", pro=pro_data)
        try:
            pg = C.page(KIND)
            V = (long_slate if kind == "slate" else long_report)(C, sw, pg, date)
        finally:
            C.close()
        if not V or sum(1 for b in V["beats"] if b.get("src")) < 8:
            print(f"desk long {kind}: not enough to show, no video")
            return None
        intro, chap_d = 3.6, 3.0
        t = intro
        for b in V["beats"]:
            b["a"] = t
            if b.get("kind") == "chapter":
                b["b"] = t + chap_d
            else:
                b["lead"] = LEAD
                b["b"] = t + LEAD + b["dur"] + TAIL
            t = b["b"]
        spec = {"series": f"long-{kind}", "badge": V["badge"], "day": V["day"], "hook": V["hook"], "end": V["end"],
                "beats": V["beats"], "parts": [b for b in V["beats"] if b.get("src")] or V["beats"],
                "timing": {"intro": intro, "outroAt": t, "total": t + 6.0, "beat": .5}}
        out_dir.mkdir(parents=True, exist_ok=True)
        name = V["name"]
        print(f"desk long {kind}: {len(V['beats'])} beats, {spec['timing']['total'] / 60:.1f} min -> {name}")
        S.render_video(spec, sw, out_dir / name, seed=f"{name}", music_file=None, template="desk_long.html", size=(1920, 1080))
    # YouTube chapters (the first at 0:00) and the manifest item (long video, YouTube only)
    ts = lambda x: f"{int(x // 60)}:{int(x % 60):02d}"
    chaps = ["0:00 Intro"] + [f"{ts(b['a'])} {b['label']}" for b in V["beats"] if b.get("kind") == "chapter"]
    tags = " ".join(f"#{x}" for x in V["tags"][:6])
    c = {"title": V["title"][:100], "tags": V["tags"] + ["evenout"],
         "description": f"{V['body']}\n\nExplore it free: https://{S.SITE}/app?ref=yt\n\n" + "\n".join(chaps) + f"\n\nStats and model projections only.\n\n{tags}"}
    if FORBID.search(json.dumps(c)):
        raise SystemExit("betting word in the long video's text")
    man_p = out_dir / "manifest.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {"date": date, "items": []}
    man["items"] = [i for i in man["items"] if i.get("id") != name]
    rel = lambda q: str(Path(q).resolve().relative_to(S.ROOT)).replace("\\", "/")
    man["items"].append({"id": name, "series": f"long-{kind}", "platform": "youtube", "long": True, "file": rel(out_dir / f"{name}.mp4"),
                         "cover": rel(out_dir / f"{name}-cover.jpg"), **c})
    man_p.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
    print("video:", out_dir / f"{name}.mp4")
    return out_dir / f"{name}.mp4"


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
            V = {"matchup": matchup, "lens": lens, "lab": lab, "lines": lines, "cup": cup, "blog": blog, "pro": pro_free}[series](C, pg, date, arg)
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
    if b and b.get("series") in ("lens", "lab", "lines", "cup", "blog", "pro"):
        out.append((b["series"], b.get("game") or b.get("topic") or b.get("post")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(S.ET).date().isoformat())
    ap.add_argument("--series", choices=["matchup", "lens", "lab", "lines", "cup", "blog", "pro"], help="one series (default: what the plan has for the date)")
    ap.add_argument("--game", help="AWAY@HOME for matchup / lens")
    ap.add_argument("--topic", help="League Lab topic (desk_plan.json lab_topics), Cup Race topic (east, west, cup, div) or blog post slug")
    ap.add_argument("--out", default=str(S.ROOT / "video" / "out"))
    ap.add_argument("--music", default=os.environ.get("VIDEO_MUSIC_PATH"))
    ap.add_argument("--pro", default=str(S.ROOT / "output" / "pro" / "latest.json"), help="Pro data json (the app as a Pro user sees it)")
    ap.add_argument("--preview", help="comma-separated times: still frames only")
    ap.add_argument("--long", nargs="?", const="auto", choices=["auto", "slate", "report"],
                    help="the long YouTube video instead: slate (Tue, Sat), report (Sun); auto = by weekday, nothing on other days")
    a = ap.parse_args()
    day = dt.date.fromisoformat(a.date)
    pro = json.loads(Path(a.pro).read_text(encoding="utf-8")) if a.pro and Path(a.pro).is_file() else None
    mf = a.music if a.music and Path(a.music).is_file() else None
    prev = [float(x) for x in a.preview.split(",")] if a.preview else None
    if a.long:
        kind = a.long if a.long != "auto" else {1: "slate", 5: "slate", 6: "report"}.get(day.weekday())
        if not kind:
            print(f"desk long: no long video on {day.strftime('%A')}s")
            return
        build_long(kind, day, Path(a.out) / a.date, pro)
        return
    todo = [(a.series, a.topic if a.series in ("lab", "cup", "blog") else a.game)] if a.series else plan_for(a.date)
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
