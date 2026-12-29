"""L1/L2 runner. See SPEC §21 and ADR-0031 for the evidence boundaries."""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.test_selection import FEATURES, ROOT, select
from scripts.test_timing import REPORTS, run, write_report


def explain(plan, verbose):
    if plan.manual:
        print("Manueller Fokus. Folgende Änderungen sind nicht Grundlage der Auswahl:")
        print("\n".join(sorted(plan.paths)) or "Keine Änderungen")
    print("Einzelregeln", " ".join(sorted(plan.rules)) or "–")
    for reason in plan.reasons:
        print(reason)
    for reason in plan.limited:
        print("EINGESCHRÄNKT", reason)
    for label, selection in (("Portabel", plan.portable), ("HA", plan.lifecycle), ("Zurückgestellt", plan.deferred)):
        print(label, len(selection))
        if verbose:
            print("\n".join(sorted(selection)))
    if plan.limited:
        print("Grundprüfung, keine Feature-Abnahme. Weiter mit make test-pr.")
    elif plan.deferred:
        print("Weitere Prüfungen mit make test-impact oder im vollständigen Validate-Lauf.")
    sys.stdout.flush()


def main(argv=None):
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--impact", action="store_true")
    modes.add_argument("--focus", action="store_true")
    modes.add_argument("--mutations", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--req")
    parser.add_argument("--feature", choices=FEATURES)
    parser.add_argument("--explain", action="store_true")
    if argv is None:
        argv = sys.argv[1:]
        for name in ("REQ", "BASE", "FEATURE"):
            if os.environ.get(name):
                argv.extend(["--" + name.lower(), os.environ[name]])
        if os.environ.get("EXPLAIN") == "1":
            argv.append("--explain")
    args = parser.parse_args(argv)
    if (args.focus or args.mutations) and (args.explain or args.feature or args.req or args.base):
        parser.error("EXPLAIN, FEATURE, REQ und BASE gehören zu test-change oder test-impact.")
    os.chdir(ROOT)
    if args.focus:
        targets = shlex.split(os.environ.get("TESTS", ""))
        if not targets or any(not t.startswith("tests/") for t in targets):
            parser.error("test-focus benötigt TESTS=tests/…")
        paths = [(ROOT / t.partition("::")[0]).resolve() for t in targets]
        if any(not p.is_relative_to(ROOT / "tests") or p == ROOT / "tests" for p in paths):
            parser.error("Nur getrennte Testpfade innerhalb tests/ sind zulässig")
        real = [p.is_relative_to(ROOT / "tests/integration") for p in paths]
        if any(real) and not all(real):
            parser.error("HA- und portable Tests getrennt aufrufen")
        flags = ["--confcutdir=tests/integration"] if all(real) else []
        return run("focus", ["-p", "no:homeassistant", *flags, *targets], started=started)
    if args.mutations:
        from scripts import mutation_smoke

        options = ["--report", str(REPORTS / "mutations.json")]
        for flag in ("CASE", "GROUP", "JOBS"):
            for value in os.environ.get(flag, "").split():
                options.extend(["--" + flag.lower(), value])
        return mutation_smoke.main(options)
    plan = select(base=args.base, req=args.req, feature=args.feature, impact=args.impact)
    explain(plan, args.explain)
    if args.explain:
        return 2 if plan.limited else 0
    profile = "impact" if args.impact else "change"
    flags = ["-p", "no:homeassistant"]
    REPORTS.mkdir(exist_ok=True, parents=True)
    directory = Path(tempfile.mkdtemp(prefix=profile + "-", dir=REPORTS))
    code = 0
    if plan.portable:
        code = run(profile, [*flags, *sorted(plan.portable)], started=started,
                   output=directory / "portable.json")
    if plan.lifecycle:
        if not sys.platform.startswith("linux"):
            print("EINGESCHRÄNKT – echte HA-Prüfung benötigt Linux.")
            code = code or 2
        else:
            ha = subprocess.run([sys.executable, "-m", "scripts.test_timing", "impact-ha", "pytest",
                                 "--confcutdir=tests/integration", *flags, *sorted(plan.lifecycle)],
                                env=dict(os.environ, BSF_TEST_REPORTS_DIR=str(directory)))
            code = code or ha.returncode
    if any("test_frontend_harness" in item for item in plan.portable) and not shutil.which("node"):
        code = code or 2
    code = code or (2 if plan.limited else 0)
    write_report(directory / "summary.json", {
        "profile": profile, "exit_code": code, "success": code == 0, "manual": plan.manual,
        "portable": sorted(plan.portable), "lifecycle": sorted(plan.lifecycle),
        "requirements": sorted(plan.rules), "limited": plan.limited, "deferred": sorted(plan.deferred),
        "wall_seconds": time.perf_counter() - started,
    })
    print(f"Gesamtergebnis · {directory / 'summary.json'}")
    return code


if __name__ == "__main__":
    sys.exit(main())
