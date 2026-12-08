"""Logic for the redesigned screens: live login, Home dashboard, Habits, Finance overview, Automation page."""
import json, os, re, threading, time
from datetime import date, datetime

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from . import android_api, finance, location, news as news_mod, notifs, quotes, theme as T, tracking
from . import scripts as scripts_mod
from . import weather as weather_mod
from .fitness import metrics
from .ui_widgets import Bar, CheckBubble, ColorDot, DotRow, Icon, LinkRow, ScriptTile, StatePill

PALETTE = [(0.349, 0.761, 0.596, 1), (0.43, 0.67, 0.90, 1), (0.94, 0.69, 0.38, 1), (0.75, 0.55, 0.90, 1), (0.47, 0.51, 0.49, 1)]


def hexc(c):
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in c[:3])


def short(text, n=70):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1] + "..."


class NewScreens:
    stat_period = "Month"

    # ------------------------------------------------------------------ helpers
    def kv2(self, label, value, big=False):
        size = f"[size={int(dp(15))}]" if big else ""
        end = "[/size]" if big else ""
        return f"[color={hexc(T.MUT)}][size={int(dp(10))}]{label}[/size][/color]\n[b]{size}{value}{end}[/b]"

    def money(self, cents):
        return tracking.fmt(cents, self.cur())

    def _kv_json(self, key):
        try:
            return json.loads(self.db.kv_get(key) or "null")
        except ValueError:
            return None

    def _name(self):
        return self.store.data["profile"].get("name", "SK") or "SK"

    def confirm(self, title, text, yes_label, on_yes, no_label="Cancel", extra=None):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        sv = ScrollView()
        lab = Label(text=text, color=T.TXT, size_hint_y=None, halign="left", valign="top", font_size=dp(13))
        lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        lab.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(8)))
        sv.add_widget(lab)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        pop = Popup(title=title, content=box, size_hint=(.92, .62), separator_color=T.ACC, background_color=T.CARD, title_color=T.TXT)
        no = Factory.Ghost(text=no_label, on_release=lambda *_: pop.dismiss())
        row.add_widget(no)
        if extra:
            row.add_widget(Factory.Ghost(text=extra[0], on_release=lambda *_: extra[1]()))
        if yes_label:
            row.add_widget(Factory.Btn(text=yes_label, on_release=lambda *_: (pop.dismiss(), on_yes())))
        box.add_widget(sv)
        box.add_widget(row)
        pop.open()

    # ------------------------------------------------------------------ login
    def focus_pin(self):
        self.lk.pin.focus = True

    def show_lock(self, *_):
        if self.ready:
            self.vault.lock()
        self.setup_mode = not self.guard.has_pin()
        ids, scr = self.lk, self.sm.get_screen("lock")
        ids.pin.text = ""
        ids.status.text = ""
        ids.go.text = "Save PIN" if self.setup_mode else "Unlock"
        ids.lk_hi.text = f"Hi {self._name()}"
        ids.lk_greet.text = "Create a PIN (4-8 digits)" if self.setup_mode else quotes.greeting()
        for b in (ids.lk_b_fp, ids.lk_b_face):
            b.disabled, b.opacity = self.setup_mode, (0.35 if self.setup_mode else 1)
        show = bool(self.store.data.get("login_info", True))
        scr.show_info = show
        self.update_clock()
        self.render_login_tasks()
        if self.ready:
            self.render_weather(self._kv_json("weather_cache"), self.db.kv_get("place_cache", ""), None)
            self.render_news(self._kv_json("news_cache"))
        self.sm.current = "lock"
        if show and self.ready:
            self.refresh_login_info()

    def update_clock(self, dt=None):
        if self.sm.current != "lock":
            return
        now = datetime.now()
        self.lk.lk_time.text = f"{now:%H:%M}:[color={hexc(T.ACC)}]{now:%S}[/color]"
        self.lk.lk_date.text = now.strftime("%A, %d %B %Y")

    def news_feeds(self):
        return news_mod.FEEDS

    def refresh_login_info(self):
        if getattr(self, "_info_busy", False) or not self.store.data.get("login_info", True):
            return
        self._info_busy = True

        def job():
            place, w, loc = "", None, None
            try:
                loc = location.current(self.store)
                if loc:
                    lat, lon, _src = loc
                    key = f"place:{lat:.2f},{lon:.2f}"
                    place = self.db.kv_get(key) or ""
                    if not place:
                        try:
                            place = location.place_name(lat, lon)
                        except Exception:
                            place = self.store.data.get("location", {}).get("name") or f"{lat:.2f}, {lon:.2f}"
                        Clock.schedule_once(lambda dt, k=key, p=place: self.db.kv_set(k, p))
                    try:
                        w = weather_mod.fetch(lat, lon)
                    except Exception:
                        w = None
                items, _errs = news_mod.fetch_news(self.news_feeds())
            except Exception:
                items = []
            finally:
                self._info_busy = False
            Clock.schedule_once(lambda dt: self._info_done(place, w, items, loc))
        threading.Thread(target=job, daemon=True).start()

    def _info_done(self, place, w, items, loc):
        if w:
            self.db.kv_set("weather_cache", json.dumps(w))
        if place:
            self.db.kv_set("place_cache", place)
        if items:
            self.db.kv_set("news_cache", json.dumps(items))
        self.render_weather(w or self._kv_json("weather_cache"), place or self.db.kv_get("place_cache", ""), loc)
        self.render_news(items or self._kv_json("news_cache"))

    def render_weather(self, w, place, loc):
        ids = self.lk
        ids.lk_loc.text = place or "Location unavailable - allow Location or set a city in Profile"
        ids.lk_live.text = "LIVE" if loc and loc[2] == "device location" else ("SAVED" if place else "OFFLINE")
        if not w:
            ids.lk_temp.text, ids.lk_cond.text = "--", "Weather unavailable"
            for i, n in enumerate(("Feels like", "Humidity", "Wind", "Rain", "UV index", "Air quality"), 1):
                ids[f"lk_w{i}"].text = self.kv2(n, "--")
            ids.lk_sun.text = "Needs internet and a location."
            return
        f = weather_mod.fmt
        ids.lk_temp.text = f(w.get("temp"), "{:.0f}", "\u00b0C")
        ids.lk_cond.text = w.get("condition") or "--"
        vals = (f(w.get("feels"), "{:.0f}", "\u00b0"), f(w.get("humidity"), "{:.0f}", "%"), f(w.get("wind"), "{:.0f}", " km/h"),
                f(w.get("rain"), "{:.0f}", "%"), f(w.get("uv"), "{:.0f}"), "--" if w.get("aqi") is None else f"AQI {w['aqi']}")
        for i, (n, v) in enumerate(zip(("Feels like", "Humidity", "Wind", "Rain", "UV index", "Air quality"), vals), 1):
            ids[f"lk_w{i}"].text = self.kv2(n, v)
        ids.lk_sun.text = (f"Sunrise {w.get('sunrise') or '--'}  |  Sunset {w.get('sunset') or '--'}  |  "
                           f"{w.get('source', '')} {(w.get('fetched_at') or '')[11:16]}")

    def render_news(self, items):
        box = self.lk.lk_news
        box.clear_widgets()
        if not items:
            box.add_widget(Factory.Muted(text="Headlines unavailable (offline?)"))
            return
        for it in items[:3]:
            row = LinkRow(orientation="vertical", size_hint_y=None, height=dp(44), url=it["link"])
            row.add_widget(Label(text=it["title"], bold=True, font_size=dp(13), color=T.TXT, halign="left", valign="middle",
                                 text_size=(dp(280), dp(24)), shorten=True, size_hint_y=None, height=dp(24)))
            row.add_widget(Label(text=f"{it['source']}  |  {news_mod.ago(it.get('ts'))}", font_size=dp(10), color=T.MUT,
                                 halign="left", text_size=(dp(280), dp(16)), size_hint_y=None, height=dp(16)))
            row.bind(on_release=lambda r: android_api.open_url(r.url))
            box.add_widget(row)

    def render_login_tasks(self):
        if not self.ready:
            return
        ids = self.lk
        pend = tracking.pending_tasks(self.db)
        ids.lk_taskchip.text = f"{len(pend)} left"
        ids.lk_tasks.clear_widgets()
        for tsk in pend[:2]:
            ids.lk_tasks.add_widget(self._row(f"[b]{tsk['title']}[/b]  [color={hexc(T.MUT)}]{'today' if tsk['due'] == date.today().isoformat() else tsk['due']}[/color]", [], 26))
        if not pend:
            ids.lk_tasks.add_widget(Factory.Muted(text="Nothing pending"))

    # ------------------------------------------------------------------ home
    def refresh_home(self):
        if not self.ready:
            return
        h, now = self.h, datetime.now()
        h.hm_date.text = now.strftime("%A, %d %B  |  %H:%M")
        h.hm_name.text = f"Hi {self._name()}"
        h.hm_avatar.text = (self._name()[:2]).upper()
        p, (streak, _best) = tracking.daily_progress(self.db), tracking.overall_streak(self.db)
        Animation(value=p["pct"] / 100, d=0.8, t="out_cubic").start(h.hm_ring)
        h.hm_pct.text = f"{p['pct']}%"
        h.hm_done.text = f"{p['done']} / {p['total']} tasks completed"
        h.hm_rem.text = f"{p['remaining']} remaining"
        h.hm_streak.text = f"{streak} day streak"
        pend = tracking.pending_tasks(self.db)
        h.hm_taskcount.text = f"{len(pend)} left"
        box = h.hm_tasks
        box.clear_widgets()
        for tsk in pend[:3]:
            cb = CheckBubble(size_hint=(None, None), size=(dp(30), dp(30)), pos_hint={"center_y": .5})
            cb.callback = lambda done, i=tsk["id"]: (tracking.set_task(self.db, i, done), Clock.schedule_once(lambda dt: self.refresh_home(), 0.25))
            due = "today" if tsk["due"] == date.today().isoformat() else tsk["due"]
            row = self._row(f"[b]{tsk['title']}[/b]", [Label(text=due, font_size=dp(11), color=T.MUT, size_hint_x=None, width=dp(70))], 34)
            row.add_widget(cb, index=len(row.children))
            box.add_widget(row)
        if not pend:
            box.add_widget(Factory.Muted(text="Nothing pending. Add tasks in Habits."))
        t = date.today()
        s, bal = tracking.month_summary(self.db, t.year, t.month), tracking.total_balance(self.db)
        h.hm_bal.text = self.money(bal)
        h.hm_inc.text, h.hm_exp.text = self.money(s["income"]), self.money(s["expense"])
        h.hm_incbar.value = 1 if s["income"] else 0
        h.hm_expbar.value = min(1, s["expense"] / s["income"]) if s["income"] else (1 if s["expense"] else 0)
        total, top = notifs.counts_today(os.path.join(self.store.base, notifs.FILE))
        h.hm_notifcount.text = f"{total} today"
        h.hm_notifs.clear_widgets()
        for name, c in top:
            h.hm_notifs.add_widget(Factory.Pill(text=f"{name}  {c}"))
        h.hm_notifmsg.text = "" if total else ("No notifications counted yet. Turn on Notification access (Automation > Reply)."
                                               if android_api.ANDROID and not android_api.notification_access_enabled() else "No notifications counted today.")
        st = self.scripts.stats()
        h.qa_auto.sub, h.qa_hab.sub, h.qa_fin.sub = f"{st['working']} working", f"{p['done']} / {p['total']} today", self.money(bal)
        grid = h.hm_scripts
        grid.clear_widgets()
        autos = [a for a in self.scripts.list() if a["on_home"]]
        for a in autos:
            tile = ScriptTile(icon=a["icon"] or "bolt", title=a["title"])
            tile.bind(on_release=lambda w, i=a["id"]: self.run_tile(i))
            grid.add_widget(tile)
        add = ScriptTile(icon="plus", title="Add new", plus=True)
        add.bind(on_release=lambda w: self.goto("auto"))
        grid.add_widget(add)
        h.hm_empty.text = "" if autos else "No automations on Home yet. Open Automation to add one."

    def run_tile(self, aid):
        a = self.scripts.get(aid)
        if not a["enabled"]:
            return self.open_script(aid)
        self.h.hm_empty.text = f"Running {a['title']}..."

        def done(res):
            def ui(dt):
                self.h.hm_empty.text = f"{a['title']}: {res['status']}. {short(res['text'], 80)}"
                if res["status"] != "success":
                    self.last_error = str(res["text"])
                    self.error_popup(self.last_error)
            Clock.schedule_once(ui)
        self.scripts.run_async(aid, None, done)

    def open_ai(self):
        self._nav_only("home")
        self.h.pages.current = "ai"

    def open_health(self):
        self._nav_only("habits")
        self.h.pages.current = "track_health"
        self.refresh_health()

    def _nav_only(self, group):
        for g in ("home", "habits", "auto", "fin", "profile"):
            self.h["nav_" + g].selected = (g == group)

    # ------------------------------------------------------------------ habits
    def refresh_habits(self):
        if not self.ready:
            return
        h, p = self.h, self.store.data["profile"]
        h.hb_date.text = datetime.now().strftime("%A, %d %B")
        if android_api.ANDROID:
            tracking.sync_device_steps(self.db, self.fit.steps_today())
        s = tracking.health_summary(self.db, "steps", "Day")
        if s["available"]:
            m = metrics(int(s["total"]), p["height_cm"], p["weight_kg"])
            vals = (f"{int(s['total']):,}", f"{int(m['kcal'])}", f"{m['km']:.2f}")
            frac = (s["total"] / max(1, p["step_goal"]), m["kcal"] / 400.0, m["km"] / 6.0)
            h.ac_src.text = "device sensor" if "device sensor" in s["sources"] else "manual entries"
        else:
            vals, frac, h.ac_src.text = ("--", "--", "--"), (0, 0, 0), "no step data yet"
        for i, (v, f, g) in enumerate(zip(vals, frac, (f"of {p['step_goal']:,}", "of 400", "of 6 km")), 1):
            h[f"ac_v{i}"].text, h[f"ac_g{i}"].text = v, g
            Animation(value=min(1, f), d=0.7, t="out_cubic").start(h[f"ac_r{i}"])
        pr, (cur, best) = tracking.daily_progress(self.db), tracking.overall_streak(self.db)
        Animation(value=pr["pct"] / 100, d=0.7).start(h.hb_ring)
        h.hb_ringtxt.text = f"{pr['done']}/{pr['total']}"
        h.hb_c1.text, h.hb_c2.text = self.kv2("Completed", pr["done"], True), self.kv2("Remaining", pr["remaining"], True)
        h.hb_c3.text, h.hb_c4.text = self.kv2("Current streak", f"{cur} days", True), self.kv2("Best streak", f"{best} days", True)
        todos = tracking.todo_list(self.db)
        h.td_count.text = f"{sum(1 for x in todos if x['done'])} of {len(todos)} done"
        box = h.td_list
        box.clear_widgets()
        for tsk in todos:
            cb = CheckBubble(size_hint=(None, None), size=(dp(30), dp(30)), done=bool(tsk["done"]), pos_hint={"center_y": .5})
            cb.callback = lambda done, i=tsk["id"]: self.td_toggle(i, done)
            col = hexc(T.MUT) if tsk["done"] else hexc(T.TXT)
            dl = Factory.Chip(text="x", size_hint=(None, None), size=(dp(34), dp(30)), pos_hint={"center_y": .5})
            dl.bind(on_release=lambda w, i=tsk["id"]: (tracking.delete_task(self.db, i), self.refresh_habits()))
            row = self._row(f"[color={col}][b]{tsk['title']}[/b][/color]", [dl], 36)
            row.add_widget(cb, index=len(row.children))
            box.add_widget(row)
        if not todos:
            box.add_widget(Factory.Muted(text="No tasks yet."))
        box = h.hb_list
        box.clear_widgets()
        for hb in self.db.q("SELECT * FROM habits WHERE archived=0 ORDER BY id"):
            c1, _b = tracking.streaks(self.db, hb["id"])
            cb = CheckBubble(size_hint=(None, None), size=(dp(32), dp(32)), done=self._habit_done(hb["id"]), pos_hint={"center_y": .5})
            cb.callback = lambda done, i=hb["id"]: self.toggle_habit(i, done)
            pill = StatePill(text=f"{c1}d", tone=list(T.ACC), pos_hint={"center_y": .5})
            rem = f"  [color={hexc(T.MUT)}]{hb['reminder']}[/color]" if hb["reminder"] else ""
            col = BoxLayout(orientation="vertical")
            col.add_widget(Label(text=f"[b]{hb['name']}[/b]{rem}", markup=True, halign="left", valign="bottom", color=T.TXT,
                                 font_size=dp(14), text_size=(dp(190), dp(26)), size_hint_y=None, height=dp(26)))
            col.add_widget(DotRow(values=tracking.week_flags(self.db, hb["id"]), size_hint=(None, None), size=(dp(80), dp(16))))
            row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(10))
            row.add_widget(cb)
            row.add_widget(col)
            row.add_widget(pill)
            box.add_widget(row)
        if not box.children:
            box.add_widget(Factory.Muted(text="No habits yet. Add your first one below."))
        h.hb_heat.values = tracking.habit_history(self.db, 35)
        self.set_stat(self.stat_period)

    def td_add(self):
        try:
            tracking.add_task(self.db, self.h.td_new.text)
            self.h.td_new.text = ""
        except ValueError as e:
            self.h.hb_msg.text = str(e)
        self.refresh_habits()

    def td_toggle(self, tid, done):
        tracking.set_task(self.db, tid, done)
        Clock.schedule_once(lambda dt: self.refresh_habits(), 0.2)

    def set_stat(self, period):
        self.stat_period = period
        h = self.h
        for n in ("Day", "Month", "Year"):
            h[f"st_{n}"].active = (n == period)
        ser = tracking.habit_series(self.db, period)
        h.hb_chart.labels = [l for l, _ in ser]
        h.hb_chart.series = [[v for _, v in ser]]
        avg = sum(v for _, v in ser) / len(ser) if ser else 0
        _cur, best = tracking.overall_streak(self.db)
        h.hb_stats.text = f"Average completion {avg:.0f}%  |  Best streak {best} days"

    # ------------------------------------------------------------------ finance overview
    def refresh_fin_home(self):
        if not self.ready:
            return
        h, t = self.h, date.today()
        s = tracking.month_summary(self.db, t.year, t.month)
        h.fn_month.text = t.strftime("%B %Y")
        h.fn_bal.text = self.money(tracking.total_balance(self.db))
        h.fn_inc.text = f"[color={hexc(T.MUT)}][size={int(dp(10))}]Income[/size][/color]\n[b][color={hexc(T.ACC)}]{self.money(s['income'])}[/color][/b]"
        h.fn_exp.text = f"[color={hexc(T.MUT)}][size={int(dp(10))}]Expense[/size][/color]\n[b][color={hexc(T.RED)}]{self.money(s['expense'])}[/color][/b]"
        h.fn_sav.text = self.kv2("Savings", self.money(s["saving"]))
        bd = tracking.category_breakdown(self.db, t.year, t.month)
        total = sum(c for _, c in bd)
        h.fn_donut.parts = [c for _, c in bd]
        h.fn_donut.colors = [list(c) for c in PALETTE]
        box = h.fn_legend
        box.clear_widgets()
        for (name, cents), col in zip(bd, PALETTE):
            pct = f"{100 * cents / total:.0f}%" if total else "0%"
            row = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
            row.add_widget(ColorDot(color=list(col), size_hint=(None, None), size=(dp(14), dp(30))))
            row.add_widget(Label(text=f"[b]{name}[/b]  [color={hexc(T.MUT)}]{pct}[/color]", markup=True, font_size=dp(12), color=T.TXT,
                                 halign="left", valign="middle", text_size=(dp(76), dp(30)), size_hint_x=None, width=dp(76)))
            row.add_widget(Label(text=self.money(cents), font_size=dp(11), color=T.SOFT, halign="right", valign="middle", text_size=(dp(84), dp(30))))
            box.add_widget(row)
        h.fn_donutmsg.text = "" if total else "No expenses this month yet. Add some under Add."
        cf = tracking.cashflow_months(self.db, 6)
        h.fn_trend.labels = [datetime.strptime(m, "%Y-%m").strftime("%b") for m, _, _ in cf]
        h.fn_trend.colors = [list(T.ACC), list(T.RED)]
        h.fn_trend.series = [[i / 100 for _, i, _ in cf], [e / 100 for _, _, e in cf]]
        h.fn_trend.unit = self.cur()
        box = h.fn_budgets
        box.clear_widgets()
        for b in tracking.budget_status(self.db, t.year, t.month):
            col = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(40), spacing=dp(4))
            col.add_widget(self._row(f"[b]{b['category']}[/b]  [color={hexc(T.MUT)}]{self.money(b['spent'])} / {self.money(b['limit'])}[/color]", [], 22))
            col.add_widget(Bar(value=b["pct"] / 100, color=list(T.RED if b["pct"] > 100 else T.ACC), size_hint_y=None, height=dp(8)))
            box.add_widget(col)
        if not box.children:
            box.add_widget(Factory.Muted(text="No budgets yet. Set one under Add."))
        box = h.fn_goals
        box.clear_widgets()
        for g in tracking.goals(self.db):
            col = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(44), spacing=dp(4))
            chip = self._chip("+500", lambda i=g["id"]: (tracking.contribute_goal(self.db, i, 50000), self.refresh_fin_home()), 60)
            row = self._row(f"[b]{g['name']}[/b]  [color={hexc(T.MUT)}]{self.money(g['saved_cents'])} of {self.money(g['target_cents'])}[/color]", [chip], 30)
            col.add_widget(row)
            col.add_widget(Bar(value=g["pct"] / 100, size_hint_y=None, height=dp(8)))
            box.add_widget(col)
        if not box.children:
            box.add_widget(Factory.Muted(text="No goals yet. Add one under Add."))
        box = h.fn_hold
        box.clear_widgets()
        for sym, pos in finance.paper_positions(self.db).items():
            q = finance.load_quote(self.db, sym)
            last = q["series"][-1][1] if q else pos["last"]
            avg = pos["cost"] / pos["qty"] if pos["qty"] else last
            pl = (last / avg - 1) * 100 if avg else 0
            col = T.ACC if pl >= 0 else T.RED
            right = Label(text=f"{last:,.2f}\n[color={hexc(col)}]{pl:+.1f}%[/color]", markup=True, font_size=dp(12), color=T.TXT,
                          halign="right", size_hint_x=None, width=dp(90))
            box.add_widget(self._row(f"[b]{sym} x {pos['qty']:g}[/b]\n[color={hexc(T.MUT)}]latest close, source in Markets[/color]", [right], 44))
        if not box.children:
            box.add_widget(Factory.Muted(text="No paper positions. Practise in Paper."))
        box = h.fn_hist
        box.clear_widgets()
        for r in tracking.recent_txns(self.db, 5):
            sign = "+" if r["kind"] == "income" else "-"
            col = hexc(T.ACC) if r["kind"] == "income" else hexc(T.TXT)
            right = Label(text=f"[color={col}][b]{sign} {self.money(r['cents'])}[/b][/color]", markup=True, font_size=dp(12), halign="right",
                          size_hint_x=None, width=dp(110))
            box.add_widget(self._row(f"[b]{r['category']}[/b]\n[color={hexc(T.MUT)}]{r['ts'][:16]}  {r['kind']}[/color]", [right], 40))
        if not box.children:
            box.add_widget(Factory.Muted(text="No transactions yet."))

    # ------------------------------------------------------------------ automation page
    def refresh_scripts(self):
        if not self.ready:
            return
        self.refresh_examples()
        h, st = self.h, self.scripts.stats()
        cell = lambda v, label, col: f"[b][size={int(dp(24))}][color={hexc(col)}]{v}[/color][/size][/b]\n[color={hexc(T.MUT)}][size={int(dp(11))}]{label}[/size][/color]"
        h.an_created.text, h.an_working.text = cell(st["created"], "Created", T.TXT), cell(st["working"], "Working", T.ACC)
        h.an_failed.text, h.an_home.text = cell(st["failed"], "Failed", T.RED), cell(st["on_home"], "On Home", T.TXT)
        box = h.sc_list
        box.clear_widgets()
        for a in self.scripts.list():
            state, _last = self.scripts.script_state(a)
            tone = {"WORKING": T.ACC, "FAILED": T.RED}.get(state, T.MUT)
            ic = Icon(kind=a["icon"] or "bolt", color=list(T.ACC), size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={"center_y": .5})
            pill = StatePill(text=state, tone=list(tone), pos_hint={"center_y": .5})
            row = self._row(f"[b]{a['title']}[/b]\n[color={hexc(T.MUT)}]{'on Home' if a['on_home'] else 'not on Home'}[/color]",
                            [pill, self._chip("Open", lambda i=a["id"]: self.open_script(i), 64)], 46)
            row.add_widget(ic, index=len(row.children))
            box.add_widget(row)
        if not box.children:
            box.add_widget(Factory.Muted(text="No scripts yet. Paste one above, or add an example below."))
        box = h.sc_hist
        box.clear_widgets()
        for r in self.scripts.recent_runs(6):
            ok = r["status"] == "success"
            right = Label(text=f"[color={hexc(T.ACC if ok else T.RED)}][b]{'Success' if ok else 'Failed'}  {r['duration'] or 0:.1f} s[/b][/color]",
                          markup=True, font_size=dp(11), halign="right", size_hint_x=None, width=dp(110))
            box.add_widget(self._row(f"[b]{r['title']}[/b]\n[color={hexc(T.MUT)}]{r['started_at'][:16]}[/color]", [right], 40))
        if not box.children:
            box.add_widget(Factory.Muted(text="No runs yet."))

    def _sc_status(self, text, ok):
        col = T.MUT if ok is None else (T.ACC if ok else T.RED)
        self.h.sc_status.text = f"[color={hexc(col)}]Status: {text}[/color]"

    def sc_run(self):
        src = self.h.sc_code.text
        if not src.strip():
            return self._sc_status("paste or choose a script first", None)
        prep, notes = scripts_mod.prepare(src)
        rep = self.scripts.analyse(prep, "script")
        text = self.scripts.format_report(dict(rep, notes=notes))
        if not rep["ok"]:
            self.last_error = text
            self._sc_status("checks failed - see Errors", False)
            self.h.sc_output.text = short(text, 400)
            return self.error_popup(text)
        perms = ", ".join(rep["permissions"]) or "none"
        self.confirm("Run this script?", f"All checks passed.\nIt will be allowed to use: {perms}\n\nApprove and run it?", "Approve and run",
                     lambda: self._sc_execute(prep))

    def _sc_execute(self, prep):
        res = self.scripts.import_source("pasted.py", prep, on_home=0)
        aid = res["id"]
        self.scripts.approve(aid, res["version_id"])
        self._sc_status("running...", None)
        self.scripts.run_async(aid, None, lambda r: Clock.schedule_once(lambda dt: self._sc_done(aid, r)))

    def _sc_done(self, aid, r):
        ok = r["status"] == "success"
        self._sc_status(f"Success in {r['duration']:.1f} s" if ok else "Failed - see Errors", ok)
        self.h.sc_output.text = short(r["text"], 500) or "-"
        box = self.h.sc_home_box
        box.clear_widgets()
        if ok:
            card = Factory.HomeAddCard()
            card.ids.name.text = self.scripts.get(aid)["title"]
            self._home_aid = aid
            box.add_widget(card)
        else:
            self.last_error = str(r["text"])
            self.error_popup(self.last_error)
        self.refresh_scripts()

    def sc_add_home(self, name):
        aid = getattr(self, "_home_aid", None)
        if aid:
            self.scripts.set_on_home(aid, True, title=name or None)
            self.h.sc_home_box.clear_widgets()
            self._sc_status("added to Home", True)
            self.refresh_scripts()

    def error_hint(self, text):
        t = text.lower()
        if "not approved" in t or "permission" in t:
            return "Add the permission to the top of the script, for example:  # permissions: notify"
        if "domain" in t:
            return "Add the website under Profile > Domains scripts may call."
        if "import" in t:
            return "Only these imports are allowed: json, math, re, datetime, time, random, statistics, collections, itertools, functools, string, decimal, fractions, textwrap, calendar, heapq, bisect, operator."
        if "syntax" in t:
            return "Check the line number. Code pasted from a chat can lose its indentation."
        return "Read the message above, fix the script, then press Run again."

    def sc_show_error(self):
        self.error_popup(getattr(self, "last_error", "") or "")

    def error_popup(self, text):
        if not text:
            return self.confirm("Errors", "No errors so far. Run a script and any problem will be shown here.", None)
        msg = f"{text}\n\nHow to fix:\n{self.error_hint(text)}"
        self.confirm("Script error", msg, None, lambda: None, no_label="Close", extra=("Copy error", lambda: Clipboard.copy(text)))

    def sc_pick_file(self):
        try:
            from plyer import filechooser
            filechooser.open_file(on_selection=lambda sel: Clock.schedule_once(lambda dt: self._file_selected(sel)), filters=["*.py"])
        except Exception:
            self._sc_status("file picker unavailable - paste the script or type its path below", False)

    def _file_selected(self, sel):
        if not sel:
            return
        try:
            if os.path.getsize(sel[0]) > 64 * 1024:
                raise ValueError("file is larger than 64 KB")
            self.h.sc_code.text = open(sel[0], encoding="utf-8").read()
            self._sc_status("file loaded - press Run", None)
        except Exception as e:
            self._sc_status(f"could not read the file ({e}) - paste it instead", False)
