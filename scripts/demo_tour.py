#!/usr/bin/env python3
"""Drive the AXIOM UI through the full workflow in a real browser (Playwright + Chromium).

Used for three things: an end-to-end UI check (console errors, failed requests, layout overflow),
README screenshots, and the demo video.

Prerequisites (dev only):
    pip install playwright && python -m playwright install chromium
    python scripts/start.py --port 8800                                     # fresh database recommended
    python adapters_example/opa_adapter.py --port 9200 --name opa
    python adapters_example/opa_adapter.py --port 9201 --name opa-naive --translation naive

    python scripts/demo_tour.py --base http://127.0.0.1:8800 --out demo_out [--record] [--pace 1.0]

With --record a WebM is written to <out>/video/ (convert with ffmpeg). Exit status 1 if any UI issue was observed.
Against a deployed instance:  python scripts/demo_tour.py --base https://axiom.example.com --auth user:password --reset
"""
from __future__ import annotations
import argparse, json, re, sys, time
from pathlib import Path
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CAPTION_JS = """(t) => { let d = document.getElementById('__cap');
  if (!d) { d = document.createElement('div'); d.id = '__cap';
    d.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:9999;max-width:78%;padding:10px 18px;border-radius:8px;' +
      'background:rgba(10,14,20,.92);color:#fff;font:600 17px/1.4 Segoe UI,system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.45);border:1px solid #6ea8fe;text-align:center;pointer-events:none';
    document.body.appendChild(d); }
  d.textContent = t; d.style.display = t ? 'block' : 'none'; }"""

class Tour:
    def __init__(self, page: Page, out: Path, pace: float):
        self.p, self.out, self.pace, self.issues, self.shots = page, out, pace, [], 0
        page.on("console", lambda m: m.type == "error" and self.issues.append(f"console.error: {m.text[:300]}"))
        page.on("pageerror", lambda e: self.issues.append(f"pageerror: {str(e)[:300]}"))
        page.on("response", lambda r: r.status >= 500 and self.issues.append(f"HTTP {r.status} {r.url}"))

    def wait(self, s: float): self.p.wait_for_timeout(int(s * 1000 * self.pace))
    def say(self, text: str, hold: float = 2.2):
        self.p.evaluate(CAPTION_JS, text); self.wait(hold)
    def nav(self, label: str):
        self.p.locator("nav.rail").get_by_role("link", name=label, exact=True).click(); self.p.wait_for_load_state("networkidle")
    def shot(self, name: str):
        self.p.evaluate(CAPTION_JS, "")
        self.shots += 1; self.p.screenshot(path=str(self.out / f"{self.shots:02d}-{name}.png"))
    def check_overflow(self, where: str):
        vw = self.p.viewport_size["width"]; sw = self.p.evaluate("document.documentElement.scrollWidth")
        if sw > vw + 1: self.issues.append(f"horizontal overflow on {where}: {sw}px > {vw}px")
    def scroll_to(self, locator):
        locator.scroll_into_view_if_needed(); self.wait(0.6)

def run(t: Tour, base: str, cases: int, policy_id: str, seed: int):
    p = t.p
    p.goto(base + "/"); p.wait_for_load_state("networkidle")
    t.say("AXIOM: differential testing for authorization policies", 3.0)
    t.say("Does your policy engine decide ALLOW / DENY the way the written policy says?", 3.0)

    # ---------------------------------------------------------------- policy
    t.nav("Policies"); t.say("1. Define the policy once, in a small canonical form")
    p.get_by_role("button", name="New policy").click()
    p.locator("form").get_by_label("Name").fill(policy_id); t.wait(0.5)
    p.locator("form").get_by_role("button", name="Create").click()
    ir = (ROOT / "examples" / "policies" / f"{policy_id}.json").read_text(encoding="utf-8"); pol = json.loads(ir)
    editor = p.get_by_label("Policy IR (JSON)"); expect(editor).to_be_visible(); editor.fill(ir)
    expect(p.get_by_text(re.compile(r"^Valid\. \d+ rules"))).to_be_visible(timeout=15000)
    t.say(f"{pol['name']}: {pol['description']}", 3.4)
    p.get_by_role("button", name="Save as new version").click()
    expect(p.get_by_text(re.compile(r"Version 1"))).to_be_visible(timeout=15000)
    t.scroll_to(p.get_by_role("heading", name="Rules")); t.say("Validated, versioned and checksummed. Rules shown in readable form", 2.6)
    t.shot("policy"); t.check_overflow("Policies")

    # single-case evaluation with the default case
    ev = p.get_by_role("button", name="Evaluate case").last
    t.scroll_to(ev); ev.click()
    expect(p.get_by_text("Oracle").first).to_be_visible(timeout=15000); t.wait(1.0)

    # ---------------------------------------------------------------- adapters
    t.nav("Adapters"); t.say("2. Connect implementations: a real Open Policy Agent server, through the adapter protocol")
    for name, port, health in (("opa", 9200, "Healthy"), ("opa-naive", 9201, "Degraded")):
        p.get_by_role("button", name="Register adapter").first.click()
        form = p.locator("form")
        form.get_by_role("textbox", name=re.compile(r"^Name")).fill(name); form.get_by_label("Endpoint").fill(f"http://127.0.0.1:{port}"); form.get_by_label("Timeout (ms)").fill("5000")
        t.wait(0.6); form.get_by_role("button", name="Register adapter").click()
        btn = p.get_by_role("button", name="Test connection"); expect(btn).to_be_visible(timeout=15000)
        if name == "opa": t.say("Policy IR is translated to Rego and evaluated by OPA itself", 2.0)
        else: t.say("opa-naive: the same policy hand-written in Rego with three subtle, common mistakes", 2.6)
        btn.click()
        expect(p.get_by_text(re.compile(r"\d+ of 88 vectors"))).to_be_visible(timeout=60000)
        txt = p.get_by_text(re.compile(r"\d+ of 88 vectors")).inner_text()
        t.say(f"{name}: conformance {txt}" + (" - fully conformant" if name == "opa" else " - boundary vectors fail"), 2.6)
        t.shot(f"adapter-{name}"); p.get_by_role("button", name="Close details").click(); t.wait(0.5)
    t.check_overflow("Adapters")

    # ---------------------------------------------------------------- experiment
    t.nav("Experiments"); p.get_by_role("button", name="New experiment").click(); p.wait_for_load_state("networkidle")
    t.say("3. Run a differential experiment: generated boundary cases, every decision compared with an independent oracle", 3.0)
    p.get_by_label("Name").fill(f"{policy_id}: OPA vs naive Rego")
    for n in ("ref_vm", "opa", "opa-naive"):
        p.locator("label.item").filter(has=p.locator("span.grow", has_text=re.compile(f"^{re.escape(n)}( ·|$)"))).locator("input").check(); t.wait(0.3)
    p.get_by_label("Strategy").select_option("boundary"); p.get_by_label("Seed", exact=True).fill(str(seed))
    p.get_by_label("Number of cases").fill(str(cases))
    p.get_by_label("Minimize witnesses").check()
    p.get_by_text("Advanced settings", exact=True).click(); p.get_by_label("Per-call timeout (ms)").fill("5000")
    t.say(f"{cases:,} boundary-directed cases, witness minimization on", 2.0)
    p.get_by_role("button", name="Create and run").click()
    expect(p.get_by_role("progressbar")).to_be_visible(timeout=15000)
    t.say("Running: oracle first, then each implementation, case by case", 1.5)
    expect(p.get_by_role("button", name="Reproduce")).to_be_visible(timeout=900000)   # shown only once the run has completed
    t.wait(1.0); t.shot("experiment"); t.check_overflow("Experiment")
    counts = p.locator(".panel", has=p.get_by_role("heading", name="Counts")).inner_text().replace("\n", "  ")
    t.say("Done: " + counts[:140], 3.2)

    # ---------------------------------------------------------------- results
    t.nav("Results"); sel = p.get_by_label("Experiment"); sel.select_option(index=1); p.wait_for_load_state("networkidle")
    t.say("4. Review results: OPA agrees with the oracle on every case; the naive Rego does not", 2.6)
    p.get_by_label("Differing only").check(); p.wait_for_load_state("networkidle"); t.wait(1.2); t.shot("results-cases")
    p.locator("table tbody tr.clickable").first.click(); t.wait(1.5)
    t.say("Each case: the state, the action, every decision, and the oracle's rule-by-rule trace", 2.8); t.shot("case-drawer")
    p.keyboard.press("Escape"); close = p.get_by_role("button", name=re.compile("Close"));
    if close.count(): close.first.click()
    for tab in ("Findings", "Metrics"):
        p.get_by_role("tab", name=tab).click(); p.wait_for_load_state("networkidle"); t.wait(1.4)
    t.say("Metrics are computed from stored rows, never typed by hand", 2.0); t.shot("metrics"); t.check_overflow("Results")
    p.get_by_role("tab", name="Reports").click(); t.wait(0.6)
    p.get_by_role("button", name="HTML", exact=True).click(); t.wait(1.5)

    # ---------------------------------------------------------------- witness
    t.nav("Witnesses"); t.say("5. Every divergence is shrunk to a minimal witness that still reproduces it", 2.6)
    p.locator(".list button.item", has_text="witness").first.click(); p.wait_for_load_state("networkidle")
    wl = p.get_by_role("link", name=re.compile(r"Witness \(\d+ → \d+\)")).first
    expect(wl).to_be_visible(timeout=15000); wl.click(); p.wait_for_load_state("networkidle")
    expect(p.get_by_role("heading", name="Minimized", exact=True)).to_be_visible(timeout=15000); t.wait(1.0)
    t.shot("witness"); t.scroll_to(p.get_by_role("heading", name="Changes", exact=True))
    t.say("Original versus minimized case, with every change listed", 2.4)
    p.get_by_role("button", name="Reproduce").click()
    expect(p.get_by_text("Reproduced (3/3)").first).to_be_visible(timeout=30000)
    t.say("Re-executed 3 times: the bug reproduces deterministically", 2.6); t.check_overflow("Witnesses")
    t.scroll_to(p.get_by_role("heading", name="Oracle trace for the minimized case")); t.wait(1.0)

    # ---------------------------------------------------------------- comparison
    t.nav("Comparison"); p.get_by_label("Experiment").select_option(index=1); p.wait_for_load_state("networkidle")
    expect(p.get_by_text("Agreement matrix")).to_be_visible(timeout=15000)
    t.say("6. Agreement matrix across all implementations", 2.4); t.shot("comparison"); t.check_overflow("Comparison")
    t.nav("Overview"); t.say("Every result is stored, reproducible from its seed, and exportable as a report", 2.8); t.shot("overview")
    t.say("AXIOM: find where implementations disagree with the policy before attackers do.", 3.5); t.say("", 0.2)

def reset(base: str, auth: str | None = None) -> None:
    """Delete experiments, policies and external adapters through the public API (fresh state for a recording)."""
    import urllib.request
    def call(method, path):
        req = urllib.request.Request(base + "/api/v1" + path, method=method)
        if auth:
            import base64; req.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
        with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read() or b"null")
    for kind in ("experiments", "policies"):
        for x in call("GET", f"/{kind}?limit=500")["items"]: call("DELETE", f"/{kind}/{x['id']}")
    for x in call("GET", "/adapters?category=external&limit=500")["items"]: call("DELETE", f"/adapters/{x['id']}")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8800"); ap.add_argument("--out", default="demo_out")
    ap.add_argument("--record", action="store_true"); ap.add_argument("--pace", type=float, default=1.0); ap.add_argument("--cases", type=int, default=1500); ap.add_argument("--policy", default="deploy-v1"); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--width", type=int, default=1440); ap.add_argument("--height", type=int, default=900); ap.add_argument("--headed", action="store_true")
    ap.add_argument("--reset", action="store_true", help="delete existing experiments, policies and external adapters first")
    ap.add_argument("--auth", help="user:password for an instance started with AXIOM_AUTH")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    if a.reset: reset(a.base.rstrip("/"), a.auth)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=not a.headed)
        creds = dict(zip(("username", "password"), a.auth.split(":", 1))) if a.auth else None
        ctx = b.new_context(viewport={"width": a.width, "height": a.height}, device_scale_factor=1, http_credentials=creds,
                            record_video_dir=str(out / "video") if a.record else None, record_video_size={"width": a.width, "height": a.height} if a.record else None)
        page = ctx.new_page(); page.set_default_timeout(20000)
        t = Tour(page, out, a.pace); t0 = time.time(); ok = True
        try:
            run(t, a.base.rstrip("/"), a.cases, a.policy, a.seed)
        except Exception as e:
            ok = False; t.issues.append(f"step failed: {type(e).__name__}: {str(e)[:500]}")
            page.screenshot(path=str(out / "failure.png"))
        ctx.close(); b.close()
    report = {"ok": ok and not t.issues, "seconds": round(time.time() - t0, 1), "screenshots": t.shots, "issues": t.issues}
    (out / "tour.json").write_text(json.dumps(report, indent=2), encoding="utf-8"); print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
