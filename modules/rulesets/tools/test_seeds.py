"""Generates a real seed for every ruleset of one game with the installed Randomizer ZX CLI.

Usage: python test_seeds.py <game id> <clean rom> <scratch dir>
Follows each ruleset's steps from manifest.json (patch steps are skipped and reported, since
patches are user-supplied). Writes validation/<game>_seed_test.json. ROMs go to the scratch dir
and are deleted afterwards; only the logs' key lines are kept.
"""
import json, os, re, shutil, subprocess, sys, time


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M = _jload(os.path.join(ROOT, "manifest.json"), encoding="utf-8")
JAR = os.path.normpath(os.path.join(ROOT, M["randomizer"]["jar"]))
JAVA = shutil.which("java") or r"C:\Program Files\Eclipse Adoptium\jre-21.0.13.10002-hotspot\bin\java.exe"


def randomize(settings, src, dst):
    t = time.time()
    p = subprocess.run([JAVA, "-Xmx4096M", "-jar", JAR, "cli", "-s", os.path.join(ROOT, settings),
                        "-i", src, "-o", dst, "-l"], capture_output=True, text=True, cwd=os.path.dirname(JAR), encoding="utf-8", errors="replace")
    log = dst + ".log"
    return {"exit": p.returncode, "seconds": round(time.time() - t, 1),
            "stdout": p.stdout.strip()[-600:], "stderr": p.stderr.strip()[-600:],
            "rom_ok": os.path.exists(dst) and os.path.getsize(dst) > 0,
            "log": _read(log, encoding="utf-8", errors="replace") if os.path.exists(log) else ""}


def header(path):
    with open(path, "rb") as fh:
        fh.seek(0xAC)
        return fh.read(4).decode("ascii", "replace")


def log_facts(log):
    f = {}
    m = re.search(r"Randomizer Version: ?(.*)", log); f["randomizer_version"] = m and m.group(1).strip()
    m = re.search(r"Random Seed: ?(-?\d+)", log); f["seed"] = m and m.group(1)
    m = re.search(r"Settings String: ?(\S+)", log); f["settings_string"] = m and m.group(1)
    roxanne = [l.strip() for l in log.splitlines() if "ROXANNE" in l.upper()][:1]
    f["roxanne_line"] = roxanne[0][:300] if roxanne else None
    f["has_trainers_section"] = "--Trainers Pokemon--" in log or "Trainers Pokemon" in log
    f["error_lines"] = [l for l in log.splitlines() if re.search(r"exception|error", l, re.I)][:5]
    return f


def main():
    game, clean, scratch = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(scratch, exist_ok=True)
    results, cache = [], {}
    for rs in [r for r in M["rulesets"] if r["game"] == game]:
        res = {"ruleset": rs["id"], "status": rs["status"], "steps": []}
        if rs["status"] == "unsupported":
            res["result"] = "skipped (unsupported)"; results.append(res); continue
        roms = {"clean_rom": clean}
        ok = True
        for st in rs["steps"]:
            if st["kind"] == "patch":
                roms[st["output"]] = clean
                res["steps"].append({"kind": "patch", "result": "SKIPPED: user-supplied patch not present; continued on the clean ROM"})
                res["patch_skipped"] = True
                continue
            src = roms[st["input"]]
            key = (st["settings"], src)
            if st["once_per_rom"] and key in cache:
                roms[st["output"]] = cache[key]; res["steps"].append({"settings": st["settings"], "result": "reused"}); continue
            dst = os.path.join(scratch, f"{rs['id']}-{st['output']}.gba")
            r = randomize(st["settings"], src, dst)
            step = {"settings": st["settings"], "input": st["input"], "exit": r["exit"], "seconds": r["seconds"],
                    "rom_written": r["rom_ok"], "header": header(dst) if r["rom_ok"] else None,
                    "stderr": r["stderr"], **log_facts(r["log"])}
            step["ok"] = r["exit"] == 0 and r["rom_ok"] and step["header"] == M["games"][game]["rom_code"][:4] and not step["error_lines"]
            ok &= step["ok"]
            res["steps"].append(step)
            roms[st["output"]] = dst
            if st["once_per_rom"]:
                cache[key] = dst
        res["result"] = "PASS" if ok else "FAIL"
        results.append(res)
        print(rs["id"], res["result"])
    out = {"game": game, "tested": time.strftime("%Y-%m-%d %H:%M"), "clean_rom": os.path.basename(clean), "results": results}
    _jdump(out, os.path.join(ROOT, "validation", f"{game}_seed_test.json"), "w", encoding="utf-8", indent=1)
    shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    main()
